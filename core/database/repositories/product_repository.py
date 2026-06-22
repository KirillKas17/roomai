from datetime import datetime
from typing import Any, List, Optional
from sqlalchemy import select, delete, func, text, insert
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import CatalogItemDB, UserProductFeedbackDB, ProductRevenueStatisticsDB, EventTraceDB
from core.logging.logger import get_logger

logger = get_logger()

class ProductRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def upsert_catalog_item(self, item_data: dict[str, Any]) -> CatalogItemDB:
        product_id = item_data["product_id"]
        stmt = select(CatalogItemDB).where(CatalogItemDB.product_id == product_id)
        result = await self.session.execute(stmt)
        db_item = result.scalars().first()

        if db_item:
            # Update fields
            db_item.title = item_data.get("title", db_item.title)
            db_item.category = item_data.get("category", db_item.category)
            db_item.image = item_data.get("image", db_item.image)
            db_item.price = item_data.get("price", db_item.price)
            db_item.attributes = item_data.get("attributes", db_item.attributes)
            db_item.embedding = item_data.get("embedding", db_item.embedding)
            db_item.source = item_data.get("source", db_item.source)
        else:
            db_item = CatalogItemDB(
                product_id=product_id,
                title=item_data["title"],
                category=item_data["category"],
                image=item_data.get("image"),
                price=item_data["price"],
                attributes=item_data.get("attributes", {}),
                embedding=item_data.get("embedding", []),
                source=item_data["source"]
            )
            self.session.add(db_item)

        await self.session.commit()
        return db_item

    async def get_catalog_item(self, product_id: str) -> Optional[CatalogItemDB]:
        stmt = select(CatalogItemDB).where(CatalogItemDB.product_id == product_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_catalog_items_by_category(self, category: str) -> List[CatalogItemDB]:
        stmt = select(CatalogItemDB).where(CatalogItemDB.category == category)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    @staticmethod
    def _row_to_catalog_item(row: dict[str, Any]) -> CatalogItemDB:
        return CatalogItemDB(
            product_id=row["product_id"],
            title=row["title"],
            category=row["category"],
            image=row["image"],
            price=row["price"],
            attributes=row["attributes"] or {},
            embedding=row["embedding"] or [],
            source=row["source"],
            created_at=row["created_at"]
        )

    async def get_visual_candidates_by_category(
        self,
        category: str,
        query_vector: List[float],
        limit: int = 50
    ) -> List[CatalogItemDB]:
        try:
            async with self.session.begin_nested():
                # PostgreSQL with pgvector
                vector_literal = "[" + ",".join(str(float(v)) for v in query_vector) + "]"
                stmt = text("""
                    SELECT c.product_id, c.title, c.category, c.image, c.price, c.attributes, c.embedding, c.source, c.created_at
                    FROM catalog_items c
                    LEFT JOIN product_embeddings e ON c.product_id = e.product_id
                    WHERE c.category = :category
                    ORDER BY e.clip_vector <=> CAST(:query_vector AS vector)
                    LIMIT :limit
                """)
                result = await self.session.execute(stmt, {
                    "category": category,
                    "query_vector": vector_literal,
                    "limit": limit,
                })
                rows = [dict(row) for row in result.mappings().all()]
                if rows:
                    return [self._row_to_catalog_item(row) for row in rows]
        except Exception as e:
            # Fallback for SQLite or when pgvector is not available
            logger.debug(f"pgvector visual retrieval failed, falling back to heuristic: {e}")
            
        stmt = select(CatalogItemDB).where(CatalogItemDB.category == category).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_visual_candidates(
        self,
        query_vector: List[float],
        limit: int = 50
    ) -> List[CatalogItemDB]:
        try:
            async with self.session.begin_nested():
                # PostgreSQL with pgvector
                vector_literal = "[" + ",".join(str(float(v)) for v in query_vector) + "]"
                stmt = text("""
                    SELECT c.product_id, c.title, c.category, c.image, c.price, c.attributes, c.embedding, c.source, c.created_at
                    FROM catalog_items c
                    LEFT JOIN product_embeddings e ON c.product_id = e.product_id
                    ORDER BY e.clip_vector <=> CAST(:query_vector AS vector)
                    LIMIT :limit
                """)
                result = await self.session.execute(stmt, {
                    "query_vector": vector_literal,
                    "limit": limit,
                })
                rows = [dict(row) for row in result.mappings().all()]
                if rows:
                    return [self._row_to_catalog_item(row) for row in rows]
        except Exception as e:
            # Fallback for SQLite
            logger.debug(f"pgvector visual retrieval failed, falling back to all catalog lookup: {e}")
            
        stmt = select(CatalogItemDB).limit(limit)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_all_catalog_items(self) -> List[CatalogItemDB]:
        stmt = select(CatalogItemDB)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def delete_catalog_item(self, product_id: str) -> bool:
        stmt = select(CatalogItemDB).where(CatalogItemDB.product_id == product_id)
        result = await self.session.execute(stmt)
        db_item = result.scalars().first()
        if db_item:
            await self.session.delete(db_item)
            await self.session.commit()
            return True
        return False

    async def add_feedback(
        self,
        product_id: str,
        event_type: str,
        task_id: Optional[str] = None,
        object_id: Optional[str] = None,
        position: Optional[int] = None,
        session_id: Optional[str] = None
    ) -> UserProductFeedbackDB:
        db_feedback = UserProductFeedbackDB(
            task_id=task_id,
            object_id=object_id,
            product_id=product_id,
            event_type=event_type,
            position=position,
            session_id=session_id
        )
        self.session.add(db_feedback)
        await self.session.commit()
        return db_feedback

    async def get_product_feedback_history(self, product_id: str) -> List[UserProductFeedbackDB]:
        stmt = select(UserProductFeedbackDB).where(UserProductFeedbackDB.product_id == product_id)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def get_product_feedback_counts(self, product_id: str) -> dict[str, int]:
        stmt = (
            select(UserProductFeedbackDB.event_type, func.count(UserProductFeedbackDB.id))
            .where(UserProductFeedbackDB.product_id == product_id)
            .group_by(UserProductFeedbackDB.event_type)
        )
        result = await self.session.execute(stmt)
        counts = {"click": 0, "ignore": 0, "purchase": 0}
        for event_type, count in result.all():
            if event_type in counts:
                counts[event_type] = count
        return counts

    async def get_all_feedback(self) -> List[UserProductFeedbackDB]:
        stmt = select(UserProductFeedbackDB)
        result = await self.session.execute(stmt)
        return list(result.scalars().all())

    async def add_trace(
        self,
        trace_id: str,
        product_id: str,
        event_source: str,
        user_id: Optional[str] = None,
        session_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> EventTraceDB:
        existing = await self.get_trace_by_id(trace_id)
        if existing:
            return existing
        trace = EventTraceDB(
            trace_id=trace_id,
            user_id=user_id,
            session_id=session_id,
            task_id=task_id,
            product_id=product_id,
            event_source=event_source,
        )
        self.session.add(trace)
        await self.session.commit()
        return trace

    async def get_trace_by_id(self, trace_id: str) -> Optional[EventTraceDB]:
        stmt = select(EventTraceDB).where(EventTraceDB.trace_id == trace_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def get_product_revenue_stats(self, product_id: str) -> Optional[ProductRevenueStatisticsDB]:
        stmt = select(ProductRevenueStatisticsDB).where(ProductRevenueStatisticsDB.product_id == product_id)
        result = await self.session.execute(stmt)
        return result.scalars().first()

    async def upsert_revenue_stats(
        self,
        product_id: str,
        impressions_delta: int = 0,
        clicks_delta: int = 0,
        conversions_delta: int = 0,
        revenue_delta: float = 0.0,
        commission_delta: float = 0.0,
    ) -> ProductRevenueStatisticsDB:
        stats = await self.get_product_revenue_stats(product_id)
        if not stats:
            stats = ProductRevenueStatisticsDB(product_id=product_id)
            self.session.add(stats)

        stats.total_impressions = max(0, (stats.total_impressions or 0) + impressions_delta)
        stats.total_clicks = max(0, (stats.total_clicks or 0) + clicks_delta)
        stats.total_conversions = max(0, (stats.total_conversions or 0) + conversions_delta)
        stats.total_revenue = max(0.0, float(stats.total_revenue or 0.0) + revenue_delta)
        stats.total_commission = max(0.0, float(stats.total_commission or 0.0) + commission_delta)

        cl = stats.total_clicks if stats.total_clicks > 0 else 0
        conv = stats.total_conversions
        imp = stats.total_impressions if stats.total_impressions > 0 else 1

        stats.ctr = round(cl / imp, 4) if imp > 0 else 0.0
        stats.cvr = round(conv / cl, 4) if cl > 0 else 0.0
        stats.epc = round(stats.total_commission / cl, 2) if cl > 0 else 0.0
        stats.revenue_per_impression = round(stats.total_revenue / imp, 4)
        stats.updated_at = datetime.utcnow()

        await self.session.commit()
        return stats
