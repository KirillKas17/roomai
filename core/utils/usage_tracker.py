from datetime import datetime
from decimal import Decimal
from typing import Optional
from core.database.session import get_db_session
from core.database.models import APIUsageDB
from core.logging.logger import get_logger

logger = get_logger()

async def record_usage(
    provider: str,
    category: str,
    model: str,
    cost_usd: float | Decimal = 0.0,
    input_units: int = 0,
    output_units: int = 0,
    task_id: Optional[str] = None,
    trace_id: Optional[str] = None,
    status: str = "success"
):
    """Records API usage and cost to the database."""
    try:
        async with get_db_session() as session:
            usage = APIUsageDB(
                task_id=task_id,
                trace_id=trace_id,
                provider=provider,
                category=category,
                model=model,
                input_units=input_units,
                output_units=output_units,
                cost_usd=Decimal(str(cost_usd)),
                status=status,
                created_at=datetime.utcnow()
            )
            session.add(usage)
            await session.commit()
            logger.info(f"Recorded usage: {provider}/{model} - ${cost_usd:.6f}")
    except Exception as e:
        logger.error(f"Failed to record API usage: {e}")
