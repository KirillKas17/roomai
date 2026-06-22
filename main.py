import os
for _k in list(os.environ.keys()):
    if _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_HTTPX_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        os.environ.pop(_k, None)
os.environ.setdefault("NO_PROXY", "*")

import asyncio
from contextlib import asynccontextmanager

from dotenv import load_dotenv

load_dotenv()

import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from api.routes import health, logs, projects, system, tasks, upload, versions, vision, mobile, sessions, products, admin, partner, affiliate, auth
from api.analytics import router as analytics_router
from core.cache.service import MemoryCache
from core.config.manager import ConfigManager
from core.events.dispatcher import EventDispatcher
from core.exceptions.base import RoomAIException
from core.logging.logger import get_logger, setup_logging
from core.observability.metrics import MetricsCollector
from core.pipeline.executor import PipelineExecutor
from core.providers.registry import ProviderRegistry, ProviderType
from core.queue.manager import TaskQueue
from core.storage.artifact_registry import ArtifactRegistry
from providers.generation.controlnet_provider import ControlNetProvider
from providers.generation.diffusers_provider import DiffusersProvider
from providers.generation.external_api_provider import ExternalAPIProvider
from providers.generation.huggingface_provider import HuggingFaceProvider

# Import providers for registration
from providers.generation.local_basic_provider import LocalBasicProvider
from providers.vision.depth_provider import DepthProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.style_provider import StyleProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider
from providers.vision.scene_classifier_provider import SceneClassifierProvider
from providers.vision.florence_provider import FlorenceProvider
from providers.vision.gemini_vision_provider import GeminiVisionProvider

from providers.llm.fallback_provider import FallbackLLMProvider
from providers.llm.ollama_provider import OllamaProvider
from providers.llm.openrouter_provider import OpenRouterProvider
from core.providers.ollama_design_reasoner import OllamaDesignReasoner

logger = get_logger()

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialization
    config = ConfigManager.get_instance()
    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)

    queue_provider = config.get("queue.provider", "local")
    if queue_provider == "celery":
        from core.queue.celery_queue import CeleryTaskQueue
        queue = CeleryTaskQueue(dispatcher)
    else:
        queue = TaskQueue(dispatcher)

    artifacts = ArtifactRegistry.get_instance()

    # Initialize Metrics and Cache
    metrics = MetricsCollector.get_instance()
    cache = MemoryCache.get_instance()

    # Register Providers
    registry = ProviderRegistry.get_instance()

    # PRODUCTION ENFORCEMENT: No Mocks in Prod
    if config.get("app.env") == "production":
        logger.info("PRODUCTION MODE: Force-disabling all mock and simulation modes.")
        config.config_dict.setdefault("app", {})["mock_mode"] = False

    storage_root = config.get("storage.root", "data")

    # LLM
    ollama_url = config.get("llm.ollama.url", "http://localhost:11434")
    ollama_model = config.get("llm.ollama.model", "llama3")
    ollama_provider = OllamaProvider(base_url=ollama_url, model=ollama_model)

    openrouter_provider = OpenRouterProvider()

    # Design LLM Brain (Ollama-based design intent reasoning)
    design_reasoner = OllamaDesignReasoner(base_url=ollama_url, model="qwen2.5:14b-instruct")

    # Composite fallback provider: Cloud-first in Production
    is_prod = config.get("app.env") == "production"
    if is_prod:
        llm_provider = FallbackLLMProvider(primary=openrouter_provider, secondary=ollama_provider)
        logger.info("[LLM] Production mode: OpenRouter is primary, Ollama is fallback.")
    else:
        llm_provider = FallbackLLMProvider(primary=ollama_provider, secondary=openrouter_provider)
        logger.info("[LLM] Dev mode: Ollama is primary, OpenRouter is fallback.")

    registry.register(ProviderType.LLM, "ollama", ollama_provider)
    registry.register(ProviderType.LLM, "ollama_design_reasoner", design_reasoner)
    registry.register(ProviderType.LLM, "openrouter", openrouter_provider)
    registry.register(ProviderType.LLM, "fallback", llm_provider, is_default=True)

    # Generation
    from providers.generation.juggernaut_provider import JuggernautProvider
    from providers.generation.realvis_provider import RealVisProvider
    from providers.generation.flux_provider import FluxProvider
    from providers.generation.sdxl_inpaint_provider import SDXLInpaintProvider
    from providers.generation.openrouter_provider import OpenRouterGenerationProvider
    from providers.generation.fal_provider import FalAIProvider
    from providers.generation.horde_provider import AIHordeProvider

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
    registry.register(ProviderType.GENERATION, "fal_ai", FalAIProvider())
    registry.register(ProviderType.GENERATION, "horde", AIHordeProvider())

    # Vision
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    registry.register(ProviderType.VISION, "style", StyleProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())
    registry.register(ProviderType.VISION, "florence", FlorenceProvider.get_instance())
    registry.register(ProviderType.VISION, "gemini", GeminiVisionProvider())

    # Startup diagnostics
    import os
    sam_provider = registry.get(ProviderType.VISION, "sam")
    if not os.path.exists(sam_provider.checkpoint) and not config.get("app.mock_mode", False):
        logger.warning(
            f"[STARTUP DIAGNOSTICS] SAM model checkpoint '{sam_provider.checkpoint}' is missing! "
            f"Object-level segmentation (Remove/Replace object) will fail."
        )
    else:
        logger.info(f"[STARTUP DIAGNOSTICS] SAM model checkpoint verified at '{sam_provider.checkpoint}'.")

    if "segmentation" in registry.list_providers(ProviderType.VISION):
        logger.info("[STARTUP DIAGNOSTICS] SegFormer segmentation provider registered successfully.")
    else:
        logger.error("[STARTUP DIAGNOSTICS] SegFormer segmentation provider is MISSING from ProviderRegistry! Disabling architectural constraints protection.")

    # Set defaults
    preferred_gen = config.get("generation.provider", "diffusers")
    if config.get("app.mock_mode", False):
        registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root=storage_root), is_default=True)
    else:
        # Check if preferred provider is registered, if not fallback to diffusers
        if preferred_gen in registry.list_providers(ProviderType.GENERATION):
            registry.register(ProviderType.GENERATION, preferred_gen, registry.get(ProviderType.GENERATION, preferred_gen), is_default=True)
        else:
            registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider(), is_default=True)

    # Init DB
    from core.database.models import Base, PricingPlanDB
    from core.database.session import engine, AsyncSessionLocal
    from sqlalchemy import text, select
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        try:
            await conn.execute(text("ALTER TABLE outbox_events ADD COLUMN next_retry_at TIMESTAMP"))
        except Exception:
            pass

    # Seed default pricing plans if empty
    async with AsyncSessionLocal() as session:
        plans_check = await session.execute(select(PricingPlanDB).limit(1))
        if not plans_check.scalars().first():
            logger.info("[DB] Seeding default pricing plans...")
            default_plans = [
                PricingPlanDB(id="roomai_pro_monthly", name="RoomAI PRO - 1 месяц", price_rub=490, credits_amount=50, is_subscription=1),
                PricingPlanDB(id="roomai_pro_yearly", name="RoomAI PRO - 1 год", price_rub=4490, credits_amount=750, is_subscription=1)
            ]
            session.add_all(default_plans)
            await session.commit()

    # Recover Pending Tasks via Outbox (Atomic migration/recovery)
    from core.database.repository import TaskRepository
    from core.database.session import AsyncSessionLocal
    from core.database.models import OutboxEventDB
    from sqlalchemy import select

    async with AsyncSessionLocal() as session:
        repo = TaskRepository(session)
        pending_tasks = await repo.get_pending_tasks()

        # Get IDs of tasks that already have a pending outbox event
        # to avoid duplication on startup.
        outbox_stmt = select(OutboxEventDB.payload).where(OutboxEventDB.status == "pending")
        res = await session.execute(outbox_stmt)
        existing_task_ids = set()
        for row in res.scalars().all():
             if isinstance(row, dict) and "task_id" in row:
                 existing_task_ids.add(row["task_id"])

        for t in pending_tasks:
            if str(t.id) not in existing_task_ids:
                outbox_event = OutboxEventDB(
                    event_type="TASK_ENQUEUE",
                    payload={"task_id": str(t.id)},
                    status="pending"
                )
                session.add(outbox_event)
                logger.info(f"Created recovery outbox event for pending task {t.id}")

        await session.commit()

    # Store in app state
    app.state.event_dispatcher = dispatcher
    app.state.pipeline_executor = executor
    app.state.task_queue = queue
    app.state.artifact_registry = artifacts
    app.state.metrics = metrics
    app.state.cache = cache

    # Start background task queue
    queue_task = None
    outbox_task = None
    from core.queue.outbox_processor import OutboxProcessor
    outbox_processor = OutboxProcessor(queue)

    if config.get("queue.provider", "local") == "local":
        queue_task = asyncio.create_task(queue.start(executor.execute))
        logger.info("Local task queue worker started.")
        # Local outbox processor
        outbox_task = asyncio.create_task(outbox_processor.start(interval=0.5))
    else:
        logger.info("Celery task queue client initialized.")
        # We still need to process outbox in Celery mode to push to the broker
        outbox_task = asyncio.create_task(outbox_processor.start(interval=0.5))
        # Trigger one-off recovery of orphaned tasks on startup
        local_q = TaskQueue(dispatcher)
        asyncio.create_task(local_q._recover_orphaned_tasks())

    gen_provider = config.get("generation.provider", "diffusers")
    allow_local = config.get("generation.allow_local_generation", False)
    if gen_provider == "horde":
        logger.info(
            "RoomAI initialized in AI Horde cloud generation mode"
            + (" (local fallback enabled)." if allow_local else " (cloud-only, no local GPU generation).")
        )
    elif allow_local:
        logger.info("RoomAI initialized in local generation mode with cloud fallback.")
    else:
        logger.info("RoomAI initialized in cloud-first orchestration mode.")

    # Initialize ProductIntelligenceService
    from core.product_intelligence.manager import ProductIntelligenceService
    rpil_service = ProductIntelligenceService.get_instance()
    await rpil_service.load()

    yield

    # Shutdown
    await rpil_service.unload()
    queue.stop()
    if queue_task:
        queue_task.cancel()
        try:
            await queue_task
        except asyncio.CancelledError:
            logger.info("Local task queue worker stopped.")

    # Cleanup ML Models
    try:
        from core.generation.lifecycle_manager import ModelLifecycleManager
        await ModelLifecycleManager.get_instance().cleanup()
        logger.info("ModelLifecycleManager cleaned up successfully.")
    except Exception as e:
        logger.error(f"Error cleaning up ModelLifecycleManager: {e}")

def create_app() -> FastAPI:
    # Initialize config and logging
    config = ConfigManager.get_instance()
    setup_logging(
        log_file=config.get("logging.file", "logs/engine.log"),
        level=config.get("logging.level", "INFO")
    )

    app = FastAPI(
        title="RoomAI API",
        description="Local Test Engine for RoomAI",
        version="0.1.0",
        lifespan=lifespan
    )

    # Frontend caching middleware: Enabled in production for performance
    @app.middleware("http")
    async def add_cache_headers(request: Request, call_next):
        response = await call_next(request)
        if request.url.path.startswith("/frontend/"):
            is_debug = config.get("app.debug", config.get("app.env", "development") != "prod")
            if is_debug:
                response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            else:
                # Production: Cache for 1 day
                response.headers["Cache-Control"] = "public, max-age=86400"
        return response

    # Static Files and UI
    app.mount("/frontend", StaticFiles(directory="frontend"), name="frontend")
    app.mount("/data", StaticFiles(directory="data"), name="data")

    @app.get("/")
    async def root():
        return RedirectResponse(url="/frontend/index.html")

    # Validation Error Handler
    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(request: Request, exc: RequestValidationError):
        logger.error(f"Validation error: {exc.errors()}")
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Invalid request data",
                    "details": exc.errors()
                }
            }
        )

    # Global Exception Handler
    @app.exception_handler(RoomAIException)
    async def roomai_exception_handler(request: Request, exc: RoomAIException):
        status_code = 500
        if exc.code in ("validation_error", "geometry_validation_error"):
            status_code = 400
        elif "not_found" in exc.code:
            status_code = 404

        return JSONResponse(
            status_code=status_code,
            content={
                "error": {
                    "code": exc.code,
                    "message": exc.message,
                    "details": exc.details
                }
            }
        )

    # Catch-all Exception Handler
    @app.exception_handler(Exception)
    async def universal_exception_handler(request: Request, exc: Exception):
        logger.exception(f"Unhandled exception: {exc!s}")

        # PRODUCTION: Do not leak internal error details to the client
        is_debug = config.get("app.debug", False)
        message = "An unexpected error occurred"
        details = str(exc) if is_debug else "Please contact support if the problem persists."

        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": message,
                    "details": details
                }
            }
        )

    # Middleware
    from api.middleware.telemetry import TelemetryMiddleware
    from api.middleware.yc_hardening import YCHardeningMiddleware
    from api.middleware.geometry_validation import GeometryValidationMiddleware
    app.add_middleware(TelemetryMiddleware)
    app.add_middleware(YCHardeningMiddleware)
    app.add_middleware(GeometryValidationMiddleware)

    # Secure CORS вЂ” explicit allowlist only, no wildcard with credentials
    cors_origins = config.get("security.cors_allow_origins", ["http://localhost:3000", "http://localhost:8000"])
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Trace-Id"],
    )

    # Prometheus metrics endpoint
    @app.get("/metrics")
    async def prometheus_metrics():
        import numpy as np
        from core.observability.metrics import MetricsCollector
        from core.observability.metrics_registry import MetricsRegistry
        from fastapi.responses import PlainTextResponse

        collector = MetricsCollector.get_instance()
        reg = MetricsRegistry.get_instance()
        stats = collector.get_stats()

        api_latencies_list = [item["duration_seconds"] for item in collector.api_latencies]
        p50 = np.percentile(api_latencies_list, 50) if api_latencies_list else 0.0
        p95 = np.percentile(api_latencies_list, 95) if api_latencies_list else 0.0
        p99 = np.percentile(api_latencies_list, 99) if api_latencies_list else 0.0

        lines = [
            "# HELP roomai_api_requests_total Total number of API requests processed.",
            "# TYPE roomai_api_requests_total counter",
            f"roomai_api_requests_total {stats.get('total_requests', 0)}",

            "# HELP roomai_api_latency_seconds_avg Average API request latency in seconds.",
            "# TYPE roomai_api_latency_seconds_avg gauge",
            f"roomai_api_latency_seconds_avg {stats.get('avg_api_latency', 0.0)}",

            "# HELP roomai_api_latency_seconds_p50 P50 API request latency in seconds.",
            "# TYPE roomai_api_latency_seconds_p50 gauge",
            f"roomai_api_latency_seconds_p50 {p50:.4f}",

            "# HELP roomai_api_latency_seconds_p95 P95 API request latency in seconds.",
            "# TYPE roomai_api_latency_seconds_p95 gauge",
            f"roomai_api_latency_seconds_p95 {p95:.4f}",

            "# HELP roomai_api_latency_seconds_p99 P99 API request latency in seconds.",
            "# TYPE roomai_api_latency_seconds_p99 gauge",
            f"roomai_api_latency_seconds_p99 {p99:.4f}",

            "# HELP roomai_errors_total Total errors by type.",
            "# TYPE roomai_errors_total counter",
        ]

        for err_type, count in stats.get("error_stats", {}).items():
            lines.append(f'roomai_errors_total{{type="{err_type}"}} {count}')

        lines.extend([
            "# HELP roomai_cache_hits_total Total online feature store cache hits.",
            "# TYPE roomai_cache_hits_total counter",
            f"roomai_cache_hits_total {reg.cache_hits}",

            "# HELP roomai_cache_misses_total Total online feature store cache misses.",
            "# TYPE roomai_cache_misses_total counter",
            f"roomai_cache_misses_total {reg.cache_misses}",

            "# HELP roomai_inference_fallbacks_total Total number of LTR/DB inference fallbacks triggered.",
            "# TYPE roomai_inference_fallbacks_total counter",
        ])

        fallback_count = stats.get("error_stats", {}).get("inference_fallback", 0)
        lines.append(f"roomai_inference_fallbacks_total {fallback_count}")

        import torch
        if torch.cuda.is_available():
            allocated = torch.cuda.memory_allocated() / (1024 * 1024)
            lines.extend([
                "# HELP roomai_gpu_memory_allocated_mb CUDA allocated memory in MB.",
                "# TYPE roomai_gpu_memory_allocated_mb gauge",
                f"roomai_gpu_memory_allocated_mb {allocated:.2f}"
            ])

        return PlainTextResponse("\n".join(lines) + "\n", media_type="text/plain; version=0.0.4")

    # Router registration
    app.include_router(health.router, prefix="/api/v1", tags=["Health"])
    app.include_router(auth.router, prefix="/api/v1")
    app.include_router(projects.router, prefix="/api/v1/projects", tags=["Projects"])
    app.include_router(tasks.router, prefix="/api/v1/tasks", tags=["Tasks"])
    app.include_router(upload.router, prefix="/api/v1/upload", tags=["Upload"])
    app.include_router(versions.router, prefix="/api/v1/versions", tags=["Versions"])
    app.include_router(vision.router, prefix="/api/v1/vision", tags=["Vision"])
    app.include_router(system.router, prefix="/api/v1", tags=["System"])
    app.include_router(logs.router, prefix="/api/v1/logs", tags=["Logs"])
    app.include_router(mobile.router, prefix="/api/v1/mobile", tags=["Mobile"])
    app.include_router(sessions.router, prefix="/api/v1/sessions", tags=["Sessions"])
    app.include_router(products.router, prefix="/api/v1/products", tags=["Product Intelligence"])
    app.include_router(analytics_router, prefix="/api/v1/analytics", tags=["Analytics"])
    app.include_router(affiliate.router, tags=["Affiliate"])


    # Debug routes
    from api.routes import debug, admin_affiliate, admin_users, admin_pricing
    if config.get("app.env") != "production":
        app.include_router(debug.router, prefix="/api/v1/debug", tags=["Debug"])

    app.include_router(admin.router, prefix="/api/v1", tags=["Admin"])
    app.include_router(admin_users.router, prefix="/api/v1", tags=["Admin Users"])
    app.include_router(admin_pricing.router, prefix="/api/v1", tags=["Admin Pricing"])
    app.include_router(admin_affiliate.router, prefix="/api/v1/admin/affiliate", tags=["Admin Affiliate"])
    app.include_router(partner.router, prefix="/api/v1", tags=["Partner"])
    return app

app = create_app()

if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=False)







