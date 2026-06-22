import uuid
from datetime import datetime

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()

class Project(Base):
    __tablename__ = "projects"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, index=True, nullable=True) # Linked to UserSubscriptionDB.user_id
    name = Column(String, nullable=False)
    description = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

    tasks = relationship("Task", back_populates="project", cascade="all, delete-orphan")
    versions = relationship("Version", back_populates="project", cascade="all, delete-orphan")

class Task(Base):
    __tablename__ = "tasks"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    status = Column(String, nullable=False, default="pending")
    current_stage = Column(String, default="idle")
    trace_id = Column(String)
    payload = Column(JSON)
    result = Column(JSON)
    error = Column(String)
    worker_id = Column(String, nullable=True)
    lease_expires_at = Column(DateTime, nullable=True)
    retry_count = Column(Integer, default=0)
    max_retries = Column(Integer, default=3)
    parent_task_id = Column(String, nullable=True)
    is_refunded = Column(Integer, default=0)  # 0 = No, 1 = Yes
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    project = relationship("Project", back_populates="tasks")
    assets = relationship("Asset", back_populates="task", cascade="all, delete-orphan")

class Asset(Base):
    __tablename__ = "assets"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    task_id = Column(String, ForeignKey("tasks.id"))
    type = Column(String, nullable=False)
    path = Column(String, nullable=False)
    metadata_json = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)

    task = relationship("Task", back_populates="assets")


class Version(Base):
    __tablename__ = "versions"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    task_id = Column(String, ForeignKey("tasks.id"), nullable=True)
    parent_id = Column(String, ForeignKey("versions.id"), nullable=True)
    version_number = Column(Integer, nullable=False)
    name = Column(String, nullable=False)
    config_snapshot = Column(JSON)
    artifacts = Column(JSON, default=list)
    scene_state = Column(JSON, nullable=True)
    thumbnail_url = Column(String)
    created_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="versions")

    __table_args__ = (
        UniqueConstraint("task_id", name="uq_version_task_id"),
        UniqueConstraint("project_id", "version_number", name="uq_project_version_number"),
    )


class EditingSessionDB(Base):
    __tablename__ = "editing_sessions"

    id = Column(String, primary_key=True)
    project_id = Column(String, ForeignKey("projects.id"), nullable=False)
    selected_object_id = Column(String, nullable=True)
    temporary_masks = Column(JSON, default=list)
    pending_operations = Column(JSON, default=list)
    recent_clicks = Column(JSON, default=list)
    preview_assets = Column(JSON, default=list)
    scene_revision_id = Column(Integer, default=1)
    scene_state_hash = Column(String, default="")
    preview_generation_epoch = Column(Integer, default=0)
    generation_epoch = Column(Integer, default=0, nullable=False)
    active_graph = Column(JSON, nullable=True)
    # history_deltas moved to SessionHistoryDB for scalability
    revision_dag = Column(JSON, default=dict)
    session_version = Column(Integer, default=1, nullable=False)
    target_scene_cache = Column(JSON, nullable=True)
    target_scene_cache_index = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    project = relationship("Project")
    history_deltas = relationship("SessionHistoryDB", back_populates="session", cascade="all, delete-orphan")


class SessionHistoryDB(Base):
    __tablename__ = "session_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(String, ForeignKey("editing_sessions.id"), nullable=False, index=True)
    revision_id = Column(Integer, nullable=False)
    parent_revision_id = Column(Integer)
    operation_id = Column(String)
    delta_json = Column(JSON, nullable=False) # Stores StateDelta details
    created_at = Column(DateTime, default=datetime.utcnow)

    session = relationship("EditingSessionDB", back_populates="history_deltas")


class CheckpointDB(Base):
    __tablename__ = "checkpoints"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    task_id = Column(String, nullable=False, index=True)
    stage = Column(String, nullable=False)
    payload = Column(JSON, nullable=False)
    assets = Column(JSON, default=list)
    status = Column(String, default="active")  # active, stale
    created_at = Column(DateTime, default=datetime.utcnow)


class EventLogDB(Base):
    __tablename__ = "event_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    channel = Column(String, nullable=False, index=True)
    message = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkerDB(Base):
    __tablename__ = "workers"

    id = Column(String, primary_key=True)
    status = Column(String, nullable=False, default="active")  # active, offline
    last_heartbeat = Column(DateTime, default=datetime.utcnow)
    metadata_json = Column(JSON, default=dict)


class CatalogItemDB(Base):
    __tablename__ = "catalog_items"

    product_id = Column(String, primary_key=True)
    title = Column(String, nullable=False)
    category = Column(String, nullable=False)
    image = Column(String)  # image URL or path
    price = Column(Numeric(12, 2), nullable=False, default=0.0) # Fixed: Consistency with affiliate prices
    attributes = Column(JSON, default=dict)
    embedding = Column(JSON, default=list)  # stored as float list
    source = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class UserProductFeedbackDB(Base):
    __tablename__ = "user_product_feedback"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String, nullable=True)
    object_id = Column(String, nullable=True)
    product_id = Column(String, ForeignKey("catalog_items.product_id"), nullable=False)
    event_type = Column(String, nullable=False)  # "click", "ignore", "purchase", "impression"
    position = Column(Integer, nullable=True)
    session_id = Column(String, nullable=True, index=True)
    trace_id = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class PricingPlanDB(Base):
    __tablename__ = "pricing_plans"

    id = Column(String(32), primary_key=True)
    name = Column(String(64), nullable=False)
    description = Column(String(255))
    price_rub = Column(Numeric(12, 2), nullable=False)
    credits_amount = Column(Integer, nullable=False)
    duration_days = Column(Integer, default=30)
    is_active = Column(Integer, default=1)
    is_subscription = Column(Integer, default=1)  # 1 for recurring, 0 for top-up packs
    created_at = Column(DateTime, default=datetime.utcnow)


class UserSubscriptionDB(Base):
    __tablename__ = "user_subscriptions"

    user_id = Column(String, primary_key=True)
    email = Column(String(255), index=True)
    phone = Column(String(32), index=True)
    is_pro = Column(Integer, default=0)  # 0 = Free, 1 = Pro
    is_blocked = Column(Integer, default=0)
    current_plan_id = Column(String(32), ForeignKey("pricing_plans.id"), nullable=True)
    expires_at = Column(DateTime, nullable=True)
    free_generations_left = Column(Integer, default=3)
    notes = Column(String(1000))
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class CreditTransactionDB(Base):
    __tablename__ = "credit_transactions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("user_subscriptions.user_id"), nullable=False, index=True)
    amount = Column(Integer, nullable=False) # positive for add, negative for spend
    type = Column(String(32), nullable=False) # purchase, usage, refund, admin_adjustment, gift
    reason = Column(String(255))
    reference_id = Column(String(128)) # task_id, purchase_id, etc.
    timestamp = Column(DateTime, default=datetime.utcnow)


class UserLogDB(Base):
    __tablename__ = "user_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, ForeignKey("user_subscriptions.user_id"), nullable=False, index=True)
    action = Column(String(64), nullable=False) # block, unblock, plan_change, etc.
    admin_id = Column(String(128))
    details = Column(JSON)
    timestamp = Column(DateTime, default=datetime.utcnow)


class RuStorePurchaseDB(Base):
    __tablename__ = "rustore_purchases"

    purchase_id = Column(String, primary_key=True)
    user_id = Column(String, nullable=False, index=True)
    product_id = Column(String, nullable=False)
    purchase_token = Column(String, nullable=False)
    status = Column(String, default="active")  # active, expired, refunded
    created_at = Column(DateTime, default=datetime.utcnow)


class AnalyticsEventDB(Base):
    __tablename__ = "analytics_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)
    user_hash = Column(String(64), nullable=False, index=True)
    session_id = Column(String(128), nullable=True, index=True)
    event_type = Column(String(64), nullable=False, index=True)
    event_category = Column(String(32), nullable=False, index=True)
    trace_id = Column(String(64), nullable=False, unique=True, index=True)
    payload_json = Column(JSON, nullable=True)
    __table_args__ = (UniqueConstraint("trace_id", name="uq_analytics_trace_id"),)


class ClickDedupDB(Base):
    __tablename__ = "click_dedup"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_hash = Column(String(64), nullable=False, index=True)
    product_id = Column(String, nullable=False, index=True)
    trace_id = Column(String(64), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow, index=True)

    __table_args__ = (
        UniqueConstraint("user_hash", "product_id", name="uq_user_product_click"),
    )


class SponsorCampaignDB(Base):
    __tablename__ = "sponsor_campaigns"

    campaign_id = Column(String(64), primary_key=True)
    partner_name = Column(String(128), nullable=False)
    category_target = Column(String(64), nullable=True, index=True)
    style_target = Column(String(64), nullable=True) # New: Target specific styles
    daily_budget = Column(Integer, nullable=True)
    total_budget = Column(Integer, nullable=True)
    bid_per_click = Column(Integer, nullable=False, default=0)
    priority_weight = Column(Integer, nullable=False, default=1)
    injection_frequency = Column(Numeric(3, 2), default=1.0) # New: 0.0 to 1.0 (frequency of injection)
    active_from = Column(DateTime, nullable=True)
    active_to = Column(DateTime, nullable=True)
    status = Column(String(16), nullable=False, default="active", index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class SponsorProductDB(Base):
    __tablename__ = "sponsor_products"

    id = Column(Integer, primary_key=True, autoincrement=True)
    campaign_id = Column(String(64), nullable=False, index=True)
    product_id = Column(String(128), nullable=False, index=True)
    boosted_score = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, nullable=False, default=datetime.utcnow)


class AffiliateContractDB(Base):
    __tablename__ = "affiliate_contracts"

    id = Column(String, primary_key=True)
    source = Column(String, nullable=False, default="admitad")
    marketplace = Column(String, nullable=False)  # "OZON", "WB", etc.
    commission_model = Column(JSON)  # {"type": "percentage", "value": 5}
    geo_rules = Column(JSON, default=list)
    status = Column(String, default="active")
    created_at = Column(DateTime, default=datetime.utcnow)


class AffiliateProductDB(Base):
    __tablename__ = "affiliate_products"

    id = Column(String, primary_key=True)
    contract_id = Column(String, ForeignKey("affiliate_contracts.id"), nullable=False) # Mandatory FK
    source = Column(String, nullable=False, default="admitad")
    title = Column(String, nullable=False)
    image_url = Column(String)
    price = Column(Numeric(12, 2), nullable=False)
    marketplace = Column(String, nullable=False)
    external_link = Column(String)
    tracking_link = Column(String)
    category_id = Column(String, index=True)
    category_label = Column(String)
    geo_rules = Column(JSON, default=list)
    promo_tags = Column(JSON, default=list)
    commission = Column(Numeric(12, 2), default=0)
    priority_score = Column(Integer, default=0)
    visual_embedding = Column(JSON, nullable=True)
    is_in_stock = Column(Integer, default=1) # Stock control
    status = Column(String, nullable=False, default="active")
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    contract = relationship("AffiliateContractDB")


class AffiliateConversionDB(Base):
    __tablename__ = "affiliate_conversions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, unique=True, index=True) # Anti double-counting
    click_id = Column(String, index=True)
    user_id = Column(String, index=True)
    product_id = Column(String, ForeignKey("affiliate_products.id"))
    amount = Column(Numeric(12, 2))
    commission = Column(Numeric(12, 2))
    status = Column(String) # "pending", "confirmed", "rejected"
    payload_raw = Column(JSON)
    created_at = Column(DateTime, default=datetime.utcnow)


class AffiliateCategoryMappingDB(Base):
    __tablename__ = "affiliate_category_mappings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    admitad_category = Column(String, nullable=False, index=True)
    roomai_category = Column(String, nullable=False, index=True)
    multiplier = Column(Integer, default=100)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        UniqueConstraint("admitad_category", "roomai_category", name="uq_admitad_roomai_category"),
    )


class UserGeoSessionDB(Base):
    __tablename__ = "user_geo_sessions"

    user_id = Column(String, primary_key=True)
    macro_region = Column(String, default="Russia")
    subregion = Column(String)  # Federal District
    city = Column(String)
    source = Column(String)  # "gps", "ip", "manual"
    lat = Column(Integer)  # scaled float
    lng = Column(Integer)
    is_locked = Column(Integer, default=1)
    locked_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class GlobalGeoConfigDB(Base):
    __tablename__ = "global_geo_config"

    region_id = Column(String, primary_key=True)  # e.g. "ru_central"
    name = Column(String, nullable=False)
    macro_region = Column(String, default="Russia")
    is_allowed = Column(Integer, default=1)
    priority_weight = Column(Integer, default=100)


class ProductRevenueStatisticsDB(Base):
    __tablename__ = "product_revenue_statistics"

    id = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(String, ForeignKey("catalog_items.product_id"), nullable=False, unique=True)
    total_impressions = Column(Integer, nullable=False, default=0)
    total_clicks = Column(Integer, nullable=False, default=0)
    total_conversions = Column(Integer, nullable=False, default=0)
    total_revenue = Column(Numeric(12, 2), nullable=False, default=0.0)
    total_commission = Column(Numeric(12, 2), nullable=False, default=0.0)
    ctr = Column(Numeric(5, 4), nullable=False, default=0.0)
    cvr = Column(Numeric(5, 4), nullable=False, default=0.0)
    epc = Column(Numeric(10, 2), nullable=False, default=0.0)
    revenue_per_impression = Column(Numeric(10, 4), nullable=False, default=0.0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class APIUsageDB(Base):
    __tablename__ = "api_usage"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_id = Column(String, nullable=True, index=True)
    trace_id = Column(String, nullable=True, index=True)
    provider = Column(String, nullable=False, index=True)  # "openrouter", "fal"
    category = Column(String, nullable=False, index=True)  # "llm", "vision", "generation"
    model = Column(String, nullable=False)
    input_units = Column(Integer, default=0)  # tokens or frames
    output_units = Column(Integer, default=0)  # tokens
    cost_usd = Column(Numeric(12, 6), default=0.0)
    status = Column(String, default="success")
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class EventTraceDB(Base):
    __tablename__ = "event_traces"

    trace_id = Column(String(64), primary_key=True)
    user_id = Column(String(128), nullable=True, index=True)
    session_id = Column(String(128), nullable=True, index=True)
    task_id = Column(String, nullable=True, index=True)
    product_id = Column(String, ForeignKey("catalog_items.product_id"), nullable=False, index=True)
    event_source = Column(String(32), nullable=False, index=True)
    created_at = Column(DateTime, default=datetime.utcnow, index=True)


class OutboxEventDB(Base):
    __tablename__ = "outbox_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    event_type = Column(String(64), nullable=False, index=True)  # e.g. "TASK_CREATED"
    payload = Column(JSON, nullable=False)
    status = Column(String(16), default="pending", index=True)  # pending, sent, failed
    retry_count = Column(Integer, default=0)
    next_retry_at = Column(DateTime, nullable=True, index=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    processed_at = Column(DateTime, nullable=True)



