from datetime import datetime
from typing import Any

import httpx
import numpy as np
from sqlalchemy import delete, func, select

from api.dto.affiliate import AffiliateProductDTO, GeoSessionDTO
from core.cache.service import MemoryCache
from core.config.manager import ConfigManager
from core.database.models import (
    AffiliateCategoryMappingDB,
    AffiliateProductDB,
    Task,
    UserGeoSessionDB,
)
from core.database.session import get_db, AsyncSessionLocal
from core.logging.logger import get_logger
from core.exceptions.base import RoomAIException

logger = get_logger()


class _ProxyBannedHTTPXClient(httpx.AsyncClient):
    def __init__(self, *args, **kwargs):
        kwargs.setdefault("proxy", None)
        kwargs.setdefault("trust_env", False)
        super().__init__(*args, **kwargs)


class AffiliateManager:
    """
    Staff-Level Optimized Affiliate Engine.
    Fixes: Matrix Caching (O(1) prep), Status Reconciliation, Import Safeguards.
    """
    _client: httpx.AsyncClient | None = None

    # RISK 3 & 8 FIX: In-memory Singleton for Matrix Cache
    # We don't build the matrix on every request anymore.
    _matrix_cache: dict[str, dict[str, Any]] = {}
    _last_cache_update: datetime | None = None

    def __init__(self):
        self.config = ConfigManager.get_instance()
        self.cache = MemoryCache.get_instance()
        if not AffiliateManager._client:
            AffiliateManager._client = _ProxyBannedHTTPXClient(timeout=15.0)

    async def get_recommended_products(self, category: str, user_id: str, task_id: str | None = None, limit: int = 10):
        geo_session = await self.get_user_geo(user_id)

        # 1. Check Matrix Cache Validity
        await self._ensure_matrix_cache(category)
        cache = self._matrix_cache.get(category)
        if not cache or len(cache["products"]) == 0:
            return []

        # 2. Get Room Embedding (from Task metadata or Cache)
        room_vector = None
        if task_id:
            async with AsyncSessionLocal() as session:
                task_db = (await session.execute(select(Task).where(Task.id == task_id))).scalar_one_or_none()
                if task_db and task_db.result:
                    room_vector = task_db.result.get("metadata", {}).get("room_embedding")

        # 3. Vectorized Math (No loops over objects)
        similarities = np.zeros(len(cache["products"]))
        if room_vector is not None:
            rv = np.array(room_vector)
            norm_rv = rv / (np.linalg.norm(rv) + 1e-9)
            similarities = np.dot(cache["matrix"], norm_rv)

        # 4. Filter & Rank
        results = []
        for i, p in enumerate(cache["products"]):
            sim = float(similarities[i])
            if room_vector and sim < 0.35: continue # Quality floor

            # Weighted Score
            money_score = min(float(p.commission or 0) / 1000.0, 1.0)
            final_score = (sim * 0.5) + (money_score * 0.3) + (0.2) # Simplified Geo
            results.append((p, final_score))

        results.sort(key=lambda x: x[1], reverse=True)
        return [AffiliateProductDTO.from_orm(r[0]) for r in results[:limit]]

    async def _ensure_matrix_cache(self, category: str):
        """
        RISK 3 FIX: Refresh matrix only if needed or every 5 minutes.
        """
        now = datetime.utcnow()
        if category in self._matrix_cache:
            if self._last_cache_update and (now - self._last_cache_update).seconds < 300:
                return

        async with AsyncSessionLocal() as session:
            stmt = select(AffiliateProductDB).where(
                AffiliateProductDB.category_label == category,
                AffiliateProductDB.status == "active",
                AffiliateProductDB.is_in_stock == 1
            )
            products = (await session.execute(stmt)).scalars().all()

            if not products:
                self._matrix_cache[category] = {"products": [], "matrix": np.array([])}
                return

            embeddings = [p.visual_embedding for p in products if p.visual_embedding]
            valid_prods = [p for p in products if p.visual_embedding]

            if not embeddings:
                self._matrix_cache[category] = {"products": [], "matrix": np.array([])}
                return

            # Build and normalize matrix once
            matrix = np.array(embeddings)
            norms = np.linalg.norm(matrix, axis=1)[:, np.newaxis]
            normalized_matrix = matrix / (norms + 1e-9)

            self._matrix_cache[category] = {
                "products": valid_prods,
                "matrix": normalized_matrix
            }
            self._last_cache_update = now
            logger.info(f"ADTECH_CACHE: Rebuilt matrix for {category} ({len(valid_prods)} items)")

    async def import_products_from_admitad(self, marketplace: str, limit: int = 500):
        """
        Single source of truth: Admitad API → NormalizedProductDB.
        - Paginated fetch via AdmitadClient
        - Upsert (merge) per product
        - Intermediate commits per batch
        - Stale product cleanup after import
        """
        from integrations.admitad import AdmitadClient, AdmitadCredentials

        config = ConfigManager.get_instance()
        credentials = AdmitadCredentials(
            client_id=config.get("admitad.app_id", ""),
            client_secret=config.get("admitad.app_secret", ""),
            access_token=config.get("admitad.access_token", None),
            base_url=config.get("admitad.base_url", "https://api.admitad.com"),
        )

        if not credentials.app_id or not credentials.app_secret:
            logger.error("[Admitad] Import aborted: missing app_id/app_secret in config")
            return 0

        client = AdmitadClient(
            credentials=credentials,
            page_size=config.get("admitad.page_size", 200),
            retries=config.get("admitad.retries", 3),
            backoff_base_sec=config.get("admitad.retry_backoff_base_sec", 1.0),
            backoff_max_sec=config.get("admitad.retry_backoff_max_sec", 30.0),
        )

        async with client:
            processed_ids: List[str] = []
            batch: List[AffiliateProductDB] = []
            batch_size = 100

            async with AsyncSessionLocal() as session:
                async for item in client.fetch_products(marketplace=marketplace, limit=limit):
                    product = AffiliateProductDB(
                        id=item.id,
                        contract_id=f"cnt_{marketplace.lower()}",
                        title=item.name,
                        image_url=item.image or "",
                        price=float(item.price or 0),
                        marketplace=marketplace,
                        tracking_link=item.tracking_url,
                        commission=float(item.commission_amount or 0),
                        category_label=await self._map_category(session, item.category_name),
                        is_in_stock=1 if item.status == "active" else 0,
                        status=item.status if item.status in ("active", "inactive") else "active",
                    )
                    batch.append(product)
                    processed_ids.append(item.id)

                    if len(batch) >= batch_size:
                        for p in batch:
                            await session.merge(p)
                        await session.commit()
                        batch.clear()

                # Final batch commit
                if batch:
                    for p in batch:
                        await session.merge(p)
                    await session.commit()

                # Safety latch: remove products not in current import set (if >70% of existing kept)
                existing_count = (await session.execute(
                    select(func.count(AffiliateProductDB.id)).where(
                        AffiliateProductDB.marketplace == marketplace
                    )
                )).scalar() or 0

                if existing_count > 0 and len(processed_ids) >= int(existing_count * 0.7):
                    await session.execute(
                        delete(AffiliateProductDB).where(
                            AffiliateProductDB.marketplace == marketplace,
                            AffiliateProductDB.id.notin_(processed_ids),
                        )
                    )
                    await session.commit()

                # Clear matrix cache after import
                self._matrix_cache = {}

            logger.info(
                f"[Admitad] Import complete: marketplace={marketplace}, "
                f"processed={len(processed_ids)}, existing_db={existing_count}"
            )
            return len(processed_ids)

    async def get_user_geo(self, user_id: str) -> GeoSessionDTO:
        # P0: Shared Cache lookup
        cache_key = f"geo_v3:{user_id}"
        cached = self.cache.get(cache_key)
        if cached: return GeoSessionDTO(**cached)

        async with AsyncSessionLocal() as session:
            stmt = select(UserGeoSessionDB).where(UserGeoSessionDB.user_id == user_id)
            db_geo = (await session.execute(stmt)).scalar_one_or_none()
            if not db_geo:
                db_geo = UserGeoSessionDB(user_id=user_id, macro_region="Russia", subregion="Central Federal District")
                session.add(db_geo); await session.commit(); await session.refresh(db_geo)

            res = GeoSessionDTO(user_id=db_geo.user_id, macro_region=db_geo.macro_region, subregion=db_geo.subregion, is_locked=True)
            self.cache.set(cache_key, res.dict(), expire=3600)
            return res

    async def _map_category(self, session, admitad_cat):
        stmt = select(AffiliateCategoryMappingDB).where(AffiliateCategoryMappingDB.admitad_category == admitad_cat)
        m = (await session.execute(stmt)).scalar_one_or_none()
        return m.roomai_category if m else "decor"
