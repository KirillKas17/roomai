import asyncio
import os
import sys
from celery import Celery
from api.dto.models import TaskDTO
from core.config.manager import ConfigManager
from core.logging.logger import get_logger, setup_logging

logger = get_logger()

# Загружаем конфигурацию
config = ConfigManager.get_instance()
redis_host = config.get("redis.host", "localhost")
redis_port = config.get("redis.port", 6379)
redis_url = f"redis://{redis_host}:{redis_port}/0"

# Инициализируем Celery
celery_app = Celery(
    "roomai",
    broker=redis_url,
    backend=redis_url
)

# Оптимальные настройки для Celery в AI-пайплайне
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    worker_concurrency=1,  # Один параллельный инференс на GPU
    worker_prefetch_multiplier=1,
    task_time_limit=300,
    task_soft_time_limit=280,
    beat_schedule={
        "sync-affiliate-products-daily": {
            "task": "roomai.affiliate.sync_products",
            "schedule": 86400.0, # Daily
        },
        "sync-inventory-hourly": {
            "task": "roomai.affiliate.sync_inventory",
            "schedule": 3600.0, # Hourly
        },
        "cleanup-old-assets-daily": {
            "task": "roomai.system.cleanup_assets",
            "schedule": 86400.0, # Daily
        },
        "recover-orphaned-tasks-minutely": {
            "task": "roomai.tasks.recover_orphaned_tasks",
            "schedule": 60.0, # Minutely
        }
    }
)

_env_initialized = False

def init_worker_env():
    global _env_initialized
    if _env_initialized:
        return

    setup_logging(
        log_file=config.get("logging.file", "logs/engine.log"),
        level=config.get("logging.level", "INFO")
    )

    logger.info("Initializing RoomAI worker environment...")

    from core.providers.registry import ProviderRegistry, ProviderType
    from providers.llm.fallback_provider import FallbackLLMProvider
    from providers.llm.ollama_provider import OllamaProvider
    from providers.llm.openrouter_provider import OpenRouterProvider
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner

    from providers.generation.local_basic_provider import LocalBasicProvider
    from providers.generation.diffusers_provider import DiffusersProvider
    from providers.generation.huggingface_provider import HuggingFaceProvider
    from providers.generation.controlnet_provider import ControlNetProvider
    from providers.generation.external_api_provider import ExternalAPIProvider
    from providers.generation.juggernaut_provider import JuggernautProvider
    from providers.generation.realvis_provider import RealVisProvider
    from providers.generation.flux_provider import FluxProvider
    from providers.generation.sdxl_inpaint_provider import SDXLInpaintProvider
    from providers.generation.openrouter_provider import OpenRouterGenerationProvider

    from providers.vision.depth_provider import DepthProvider
    from providers.vision.sam_provider import SAMProvider
    from providers.vision.style_provider import StyleProvider
    from providers.vision.segmentation_provider import SemanticSegmentationProvider
    from providers.vision.scene_classifier_provider import SceneClassifierProvider

    registry = ProviderRegistry.get_instance()
    storage_root = config.get("storage.root", "data")

    # LLM
    ollama_url = config.get("llm.ollama.url", "http://localhost:11434")
    ollama_model = config.get("llm.ollama.model", "qwen2.5-14b-instruct")
    ollama_provider = OllamaProvider(base_url=ollama_url, model=ollama_model)
    openrouter_provider = OpenRouterProvider()
    design_reasoner = OllamaDesignReasoner(base_url=ollama_url, model="qwen2.5:14b-instruct")
    llm_provider = FallbackLLMProvider(primary=ollama_provider, secondary=openrouter_provider)

    registry.register(ProviderType.LLM, "ollama", ollama_provider)
    registry.register(ProviderType.LLM, "ollama_design_reasoner", design_reasoner)
    registry.register(ProviderType.LLM, "openrouter", openrouter_provider)
    registry.register(ProviderType.LLM, "fallback", llm_provider, is_default=True)

    # Generation
    registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root=storage_root))
    registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider())
    registry.register(ProviderType.GENERATION, "huggingface", HuggingFaceProvider())
    registry.register(ProviderType.GENERATION, "controlnet", ControlNetProvider())
    registry.register(ProviderType.GENERATION, "external_api", ExternalAPIProvider())
    registry.register(ProviderType.GENERATION, "juggernaut", JuggernautProvider())
    registry.register(ProviderType.GENERATION, "realvis", RealVisProvider())
    registry.register(ProviderType.GENERATION, "flux", FluxProvider())
    registry.register(ProviderType.GENERATION, "sdxl_inpaint", SDXLInpaintProvider())
    registry.register(ProviderType.GENERATION, "openrouter", OpenRouterGenerationProvider())

    # Vision
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    registry.register(ProviderType.VISION, "style", StyleProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())

    # Set default generator
    preferred_gen = config.get("generation.provider", "diffusers")
    if config.get("app.mock_mode", False):
        registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root=storage_root), is_default=True)
    else:
        if preferred_gen in registry.list_providers(ProviderType.GENERATION):
            registry.register(ProviderType.GENERATION, preferred_gen, registry.get(ProviderType.GENERATION, preferred_gen), is_default=True)
        else:
            registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider(), is_default=True)

    # Init DB schema if not exists
    from core.database.models import Base
    from core.database.session import engine

    async def create_tables():
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(create_tables())

    _env_initialized = True
    logger.info("RoomAI worker environment initialized.")

@celery_app.task(name="roomai.tasks.execute_pipeline_task")
def execute_pipeline_task(task_data: dict) -> dict:
    """Синхронная обертка для выполнения асинхронного пайплайна в Celery воркере"""
    init_worker_env()

    logger.info(f"Celery picked up task: {task_data.get('id')}")
    task_dto = TaskDTO.model_validate(task_data)

    from core.events.dispatcher import EventDispatcher
    from core.pipeline.executor import PipelineExecutor

    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(executor.execute(task_dto))

    logger.info(f"Celery task {task_dto.id} completed.")
    return {"task_id": str(task_dto.id), "status": "completed"}

@celery_app.task(name="roomai.affiliate.sync_products")
def sync_products_task():
    init_worker_env()
    from core.product_intelligence.affiliate_manager import AffiliateManager
    manager = AffiliateManager()
    config = ConfigManager.get_instance()

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    marketplace_slugs = config.get(
        "admitad.marketplace_slugs",
        {"ozon": "ozon", "wb": "wb", "aliexpress": "aliexpress"},
    )
    if isinstance(marketplace_slugs, dict):
        slugs = list(marketplace_slugs.values())
    else:
        slugs = list(marketplace_slugs)

    for mp in slugs:
        loop.run_until_complete(manager.import_products_from_admitad(marketplace=mp))

    logger.info(f"Affiliate products sync completed for {len(slugs)} marketplaces.")

@celery_app.task(name="roomai.affiliate.sync_inventory")
def sync_inventory_task():
    init_worker_env()
    from core.product_intelligence.affiliate_manager import AffiliateManager
    manager = AffiliateManager()

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(manager.sync_inventory())
    logger.info("Affiliate inventory sync completed.")

async def run_assets_cleanup():
    """Internal async logic for asset cleanup."""
    from core.storage.asset_manager import AssetManager
    from core.database.session import AsyncSessionLocal
    from sqlalchemy import select
    from core.database.models import Asset
    from datetime import datetime, timedelta
    import os
    import time

    logger.info("Starting asset cleanup logic...")
    asset_mgr = AssetManager.get_instance()

    # 1. Cleanup old masks (older than 3 days)
    cutoff = datetime.utcnow() - timedelta(days=3)
    async with AsyncSessionLocal() as session:
        stmt = select(Asset).where(Asset.type == "mask").where(Asset.created_at < cutoff)
        res = await session.execute(stmt)
        old_masks = res.scalars().all()

        for mask in old_masks:
            try:
                await asset_mgr.delete_asset(mask.path)
                await session.delete(mask)
                logger.info(f"Deleted old mask asset: {mask.path}")
            except Exception as e:
                logger.error(f"Failed to cleanup mask {mask.path}: {e}")

        await session.commit()

    # 2. Cleanup temp/uploads folder (older than 7 days)
    uploads_dir = os.path.join(asset_mgr.storage_root, "uploads")
    if os.path.exists(uploads_dir):
        upload_cutoff = time.time() - (7 * 86400)
        for f in os.listdir(uploads_dir):
            f_path = os.path.join(uploads_dir, f)
            if os.path.getmtime(f_path) < upload_cutoff:
                try:
                    os.remove(f_path)
                    logger.info(f"Deleted old temporary upload: {f}")
                except Exception as e:
                    logger.error(f"Failed to delete temp file {f}: {e}")

@celery_app.task(name="roomai.system.cleanup_assets")
def cleanup_assets_task():
    """Daily cleanup of old temporary assets to save storage costs."""
    init_worker_env()
    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(run_assets_cleanup())
    logger.info("Asset cleanup task completed.")


@celery_app.task(name="roomai.tasks.recover_orphaned_tasks")
def recover_orphaned_tasks_task():
    init_worker_env()
    from core.queue.manager import TaskQueue
    from core.events.dispatcher import EventDispatcher

    dispatcher = EventDispatcher()
    queue = TaskQueue(dispatcher)

    try:
        loop = asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)

    loop.run_until_complete(queue._recover_orphaned_tasks())
    logger.info("Celery periodic task: recover_orphaned_tasks completed.")
