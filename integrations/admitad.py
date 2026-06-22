from __future__ import annotations

import asyncio
import logging
import random
import time
from typing import Any, AsyncIterator, Dict, List, Optional

import httpx
from pydantic import BaseModel, Field, ValidationError
from urllib.parse import urlencode

from core.logging.logger import get_logger


logger = get_logger()


class AdmitadCredentials(BaseModel):
    app_id: str = Field(default="", alias="client_id")
    app_secret: str = Field(default="", alias="client_secret")
    base_url: str = Field(default="https://api.admitad.com")
    access_token: Optional[str] = None


class AdmitadProductResponse(BaseModel):
    id: str
    name: str
    image: Optional[str] = ""
    price: Optional[float] = 0.0
    tracking_url: str = ""
    category_name: Optional[str] = ""
    commission_amount: Optional[float] = 0.0
    marketplace: str = "admitad"
    status: str = "active"


class AdmitadProductsPage(BaseModel):
    items: List[AdmitadProductResponse]
    total_count: int = 0
    has_next: bool = False
    next_offset: int = 0


class _AdmitadError(Exception):
    def __init__(self, status_code: int, body: str):
        self.status_code = status_code
        self.body = body
        super().__init__(f"Admitad API error {status_code}: {body[:200]}")


class AdmitadClient:
    """
    Single Admitad API client.
    - Paginated product fetch
    - Exponential backoff retry
    - Rate limit awareness (429 handling with Retry-After)
    - No mock data, no hardcoded lists
    """

    MIN_PRODUCTS = 1
    DEFAULT_PAGE_SIZE = 200

    def __init__(
        self,
        credentials: Optional[AdmitadCredentials] = None,
        *,
        access_token: Optional[str] = None,
        app_id: str = "",
        app_secret: str = "",
        base_url: str = "https://api.admitad.com",
        page_size: int = DEFAULT_PAGE_SIZE,
        retries: int = 3,
        backoff_base_sec: float = 1.0,
        backoff_max_sec: float = 30.0,
        rate_limit_per_min: int = 60,
    ):
        self.base_url = base_url.rstrip("/")
        self.page_size = max(1, min(page_size, 500))
        self._retries = max(0, retries)
        self._backoff_base = backoff_base_sec
        self._backoff_max = backoff_max_sec
        self._rate_limit_per_min = max(1, rate_limit_per_min)
        self._request_timestamps: List[float] = []

        self._credentials = credentials or AdmitadCredentials(
            client_id=app_id,
            client_secret=app_secret,
            base_url=self.base_url,
            access_token=access_token,
        )
        self._http = httpx.AsyncClient(
            timeout=httpx.Timeout(connect=5.0, read=20.0, write=15.0, pool=5.0)
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def __aenter__(self) -> "AdmitadClient":
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        await self.close()

    def _headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/json",
            "User-Agent": "RoomAI-AffiliateSync/1.0",
        }
        token = self._credentials.access_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        app_id = self._credentials.app_id or ""
        app_secret = self._credentials.app_secret or ""
        if app_id and app_secret:
            headers["Client-Id"] = app_id
            headers["Access-Token"] = app_secret
        return headers

    def _build_url(self, path: str, params: Optional[Dict[str, Any]] = None) -> str:
        sanitized = {k: v for k, v in (params or {}).items() if v is not None}
        return f"{self.base_url}/{path.lstrip('/')}?{urlencode(sanitized, doseq=True)}"

    def _enforce_rate_limit(self) -> None:
        """Drop timestamps older than 60s and sleep if at limit."""
        now = time.time()
        window = 60.0
        self._request_timestamps = [
            t for t in self._request_timestamps if now - t <= window
        ]
        if len(self._request_timestamps) >= self._rate_limit_per_min:
            sleep_for = window - (now - self._request_timestamps[0]) + 0.05
            if sleep_for > 0:
                time.sleep(sleep_for)
            self._request_timestamps = [
                t for t in self._request_timestamps if time.time() - t <= window
            ]

    async def _request(self, method: str, url: str) -> httpx.Response:
        last_exc: Optional[Exception] = None
        last_status = None

        for attempt in range(self._retries + 1):
            self._enforce_rate_limit()
            self._request_timestamps.append(time.time())

            try:
                response = await self._http.request(method, url, headers=self._headers())
            except httpx.HTTPError as exc:
                last_exc = exc
                last_status = None
                if attempt >= self._retries:
                    break
                await asyncio.sleep(
                    min(self._backoff_base * (2**attempt) + random.uniform(0, 0.5), self._backoff_max)
                )
                continue

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                try:
                    wait = float(retry_after) if retry_after else self._backoff_base * (2**attempt)
                except ValueError:
                    wait = self._backoff_base * (2**attempt)
                wait = min(wait, self._backoff_max)
                logger.warning(f"[Admitad] Rate limited (429). Retrying in {wait:.1f}s...")
                await asyncio.sleep(wait)
                continue

            if response.status_code >= 500:
                last_status = response.status_code
                if attempt >= self._retries:
                    break
                await asyncio.sleep(
                    min(self._backoff_base * (2**attempt) + random.uniform(0, 0.5), self._backoff_max)
                )
                continue

            if response.status_code >= 400 and response.status_code != 429:
                # Client error — do not retry
                raise _AdmitadError(response.status_code, response.text)

            return response

        if last_status is not None:
            raise _AdmitadError(last_status, str(last_exc) if last_exc else "Server error")
        if last_exc is not None:
            raise last_exc
        raise RuntimeError("Admitad request failed with no exception")

    def _parse_products_page(self, body: Dict[str, Any]) -> AdmitadProductsPage:
        raw_items = body.get("results", [])
        items: List[AdmitadProductResponse] = []
        for raw in raw_items:
            try:
                items.append(AdmitadProductResponse.model_validate(raw))
            except ValidationError as exc:
                logger.warning(f"[Admitad] Skipping invalid product record: {exc}")
        return AdmitadProductsPage(
            items=items,
            total_count=int(body.get("_meta", {}).get("total_count", len(items))),
            has_next=bool(body.get("_links", {}).get("next")),
            next_offset=int(body.get("_meta", {}).get("offset", 0)) + len(raw_items),
        )

    async def fetch_products(
        self,
        marketplace: str,
        limit: int = 500,
    ) -> AsyncIterator[AdmitadProductResponse]:
        """
        Paginate through Admitad products for a marketplace slug.
        Yields individual AdmitadProductResponse items.
        """
        slug = marketplace.strip().lower()
        offset = 0
        page_size = min(self.page_size, limit)
        yielded = 0

        while yielded < limit:
            path = f"/products/{slug}/"
            params = {
                "limit": page_size,
                "offset": offset,
                "active": 1,
            }
            url = self._build_url(path, params)

            try:
                response = await self._request("GET", url)
                body = response.json()
            except _AdmitadError as exc:
                logger.error(f"[Admitad] Failed to fetch products for {marketplace}: {exc}")
                break

            page = self._parse_products_page(body)

            if not page.items:
                logger.info(f"[Admitad] No more products for {marketplace} at offset {offset}")
                break

            for item in page.items:
                if yielded >= limit:
                    break
                yield item
                yielded += 1

            if not page.has_next or len(page.items) < page_size:
                break

            offset = page.next_offset

        logger.info(f"[Admitad] Fetched {yielded} products for marketplace={marketplace}")
