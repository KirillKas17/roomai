from datetime import datetime, timedelta
from typing import List, Optional, Any
from sqlalchemy import select, update, func, or_, desc
from sqlalchemy.ext.asyncio import AsyncSession
from core.database.models import UserSubscriptionDB, PricingPlanDB, CreditTransactionDB, UserLogDB, Task, AffiliateConversionDB
from core.logging.logger import get_logger

logger = get_logger()

class AdminRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def search_users(
        self,
        query: Optional[str] = None,
        is_pro: Optional[int] = None,
        is_blocked: Optional[int] = None,
        limit: int = 50,
        offset: int = 0
    ) -> List[UserSubscriptionDB]:
        stmt = select(UserSubscriptionDB)
        if query:
            stmt = stmt.where(or_(
                UserSubscriptionDB.user_id.ilike(f"%{query}%"),
                UserSubscriptionDB.email.ilike(f"%{query}%"),
                UserSubscriptionDB.phone.ilike(f"%{query}%")
            ))
        if is_pro is not None:
            stmt = stmt.where(UserSubscriptionDB.is_pro == is_pro)
        if is_blocked is not None:
            stmt = stmt.where(UserSubscriptionDB.is_blocked == is_blocked)

        stmt = stmt.order_by(desc(UserSubscriptionDB.created_at)).limit(limit).offset(offset)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def get_user_count(self) -> int:
        stmt = select(func.count(UserSubscriptionDB.user_id))
        res = await self.session.execute(stmt)
        return res.scalar() or 0

    async def get_user_by_id(self, user_id: str) -> Optional[UserSubscriptionDB]:
        stmt = select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == user_id)
        res = await self.session.execute(stmt)
        return res.scalars().first()

    async def update_user(self, user_id: str, **kwargs) -> Optional[UserSubscriptionDB]:
        user = await self.get_user_by_id(user_id)
        if user:
            for key, value in kwargs.items():
                if hasattr(user, key):
                    setattr(user, key, value)
            return user
        return None

    async def add_credit_transaction(
        self,
        user_id: str,
        amount: int,
        tx_type: str,
        reason: str = None,
        reference_id: str = None
    ) -> CreditTransactionDB:
        tx = CreditTransactionDB(
            user_id=user_id,
            amount=amount,
            type=tx_type,
            reason=reason,
            reference_id=reference_id
        )
        self.session.add(tx)

        # Also update the user's balance
        stmt = (
            update(UserSubscriptionDB)
            .where(UserSubscriptionDB.user_id == user_id)
            .values(free_generations_left=UserSubscriptionDB.free_generations_left + amount)
        )
        await self.session.execute(stmt)
        return tx

    async def log_admin_action(self, user_id: str, action: str, admin_id: str, details: Any = None):
        log = UserLogDB(
            user_id=user_id,
            action=action,
            admin_id=admin_id,
            details=details
        )
        self.session.add(log)

    async def get_all_plans(self, active_only: bool = True) -> List[PricingPlanDB]:
        stmt = select(PricingPlanDB)
        if active_only:
            stmt = stmt.where(PricingPlanDB.is_active == 1)
        res = await self.session.execute(stmt)
        return list(res.scalars().all())

    async def upsert_plan(self, plan_data: dict) -> PricingPlanDB:
        plan_id = plan_data.get("id")
        stmt = select(PricingPlanDB).where(PricingPlanDB.id == plan_id)
        res = await self.session.execute(stmt)
        plan = res.scalars().first()

        if plan:
            for key, value in plan_data.items():
                setattr(plan, key, value)
        else:
            plan = PricingPlanDB(**plan_data)
            self.session.add(plan)

        return plan

    async def get_business_analytics(self) -> dict:
        # User distribution per tier
        stmt = select(UserSubscriptionDB.is_pro, func.count(UserSubscriptionDB.user_id)).group_by(UserSubscriptionDB.is_pro)
        res = await self.session.execute(stmt)
        tier_dist = {str(is_pro): count for is_pro, count in res.all()}

        # 1. Affiliate Revenue
        stmt_aff = select(func.sum(AffiliateConversionDB.amount)).where(AffiliateConversionDB.status == "approved")
        res_aff = await self.session.execute(stmt_aff)
        affiliate_rev = float(res_aff.scalar() or 0.0)

        # 2. Direct Subscription Revenue (from successful RuStore purchases)
        from core.database.models import RuStorePurchaseDB, PricingPlanDB
        stmt_direct = (
            select(func.sum(PricingPlanDB.price_rub))
            .join(RuStorePurchaseDB, RuStorePurchaseDB.product_id == PricingPlanDB.id)
            .where(RuStorePurchaseDB.status == "active")
        )
        res_direct = await self.session.execute(stmt_direct)
        direct_rev = float(res_direct.scalar() or 0.0)

        total_revenue = affiliate_rev + direct_rev

        # User growth (last 30 days)
        thirty_days_ago = datetime.utcnow() - timedelta(days=30)
        stmt_growth = select(func.count(UserSubscriptionDB.user_id)).where(UserSubscriptionDB.created_at >= thirty_days_ago)
        res_growth = await self.session.execute(stmt_growth)
        new_users_30d = res_growth.scalar() or 0

        return {
            "tier_distribution": tier_dist,
            "total_revenue_rub": round(total_revenue, 2),
            "affiliate_revenue_rub": round(affiliate_rev, 2),
            "direct_revenue_rub": round(direct_rev, 2),
            "new_users_30d": new_users_30d,
            "total_users": await self.get_user_count()
        }
