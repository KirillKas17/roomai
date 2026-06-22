from typing import Any, Dict, Optional
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode
from core.logging.logger import get_logger
from core.database.repositories.product_repository import ProductRepository
from sqlalchemy.ext.asyncio import AsyncSession

logger = get_logger()

_revenue_stats = {
    "ozon": {"epc": 80.0, "ctr": 0.035, "cvr": 0.028},
    "wb": {"epc": 65.0, "ctr": 0.032, "cvr": 0.025},
    "wildberries": {"epc": 65.0, "ctr": 0.032, "cvr": 0.025},
    "yandex": {"epc": 40.0, "ctr": 0.022, "cvr": 0.018},
    "yandex_market": {"epc": 40.0, "ctr": 0.022, "cvr": 0.018},
    "aliexpress": {"epc": 30.0, "ctr": 0.020, "cvr": 0.015},
    "admitad": {"epc": 55.0, "ctr": 0.030, "cvr": 0.024},
    "default": {"epc": 45.0, "ctr": 0.028, "cvr": 0.022},
}


def get_source_revenue_stats(source: str) -> dict:
    source = (source or "default").lower().strip()
    return _revenue_stats.get(source, _revenue_stats["default"])


# Affiliate configuration for marketplaces
PARTNER_PARAMS = {
    "ozon": {"partner": "roomai"},
    "wb": {"ref": "roomai"},
    "wildberries": {"ref": "roomai"},
    "yandex": {"clid": "roomai_clid", "vid": "roomai_vid"},
    "yandex_market": {"clid": "roomai_clid", "vid": "roomai_vid"},
    "aliexpress": {"ref": "roomai_ae"},
    "default": {"utm_source": "roomai", "utm_medium": "affiliate"}
}

def generate_affiliate_url(url: str, source: str) -> str:
    """
    Append affiliate parameters to the marketplace URL based on the source.
    """
    if not url:
        return ""
        
    src = source.lower().strip()
    partner_data = PARTNER_PARAMS.get(src, PARTNER_PARAMS["default"])
    
    try:
        parsed_url = urlparse(url)
        query_params = dict(parse_qsl(parsed_url.query))
        # Update with partner params
        query_params.update(partner_data)
        
        new_query = urlencode(query_params)
        parsed_url = parsed_url._replace(query=new_query)
        return urlunparse(parsed_url)
    except Exception as e:
        logger.error(f"Failed to generate affiliate URL for {url}: {e}")
        return url

async def track_product_click(
    product_id: str,
    session: AsyncSession,
    task_id: Optional[str] = None,
    object_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Record a click event for a product to feed back into the learning loop.
    Also returns revenue context derived from historical marketplace stats.
    """
    logger.info(f"Tracking click event for product {product_id} (task: {task_id}, object: {object_id})")
    repo = ProductRepository(session)
    db_feedback = await repo.add_feedback(
        product_id=product_id,
        event_type="click",
        task_id=task_id,
        object_id=object_id
    )
    prod = await repo.get_catalog_item(product_id)
    source = getattr(prod, "source", "default") if prod else "default"
    rev_stats = get_source_revenue_stats(source)
    return {
        "feedback_id": db_feedback.id,
        "product_id": db_feedback.product_id,
        "event_type": db_feedback.event_type,
        "created_at": db_feedback.created_at.isoformat(),
        "revenue_context": {
            "source": source,
            "source_epc": rev_stats["epc"],
            "source_ctr": rev_stats["ctr"],
            "source_cvr": rev_stats["cvr"],
        },
    }
