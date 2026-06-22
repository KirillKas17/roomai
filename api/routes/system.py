
import torch
from fastapi import APIRouter, Request, Depends
from api.routes.admin_users import verify_admin

from core.config.manager import ConfigManager
from core.providers.registry import ProviderRegistry, ProviderType

router = APIRouter(prefix="/system", tags=["System"])

@router.get("/health")
async def health_check(request: Request):
    config = ConfigManager.get_instance()
    registry = ProviderRegistry.get_instance()

    # 1. GPU Check
    vram_mb = 0
    gpu_status = "unavailable"
    cuda_available = torch.cuda.is_available()
    gpu_name = "N/A"
    torch_cuda = torch.version.cuda or "None"

    if cuda_available:
        gpu_status = "ok"
        vram_mb = torch.cuda.get_device_properties(0).total_memory / (1024**2)
        gpu_name = torch.cuda.get_device_name(0)

    # 2. Ollama Check
    ollama_status = "unavailable"
    ollama_url = config.get("llm.ollama.url", "http://localhost:11434")
    ollama_model = config.get("llm.ollama.model", "llama3")
    try:
        import httpx
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.get(f"{ollama_url.rstrip('/')}/api/tags")
            if resp.status_code == 200:
                ollama_status = "ok"
                tags = resp.json().get("models", [])
                available_models = [m.get("name", "") for m in tags]
                if ollama_model not in available_models:
                    logger.warning(f"[STARTUP DIAGNOSTICS] Ollama model '{ollama_model}' not found. Available: {available_models}")
            else:
                ollama_status = "error"
    except Exception as e:
        ollama_status = "unavailable"
        logger.warning(f"[STARTUP DIAGNOSTICS] Ollama health check failed: {e}")

    return {
        "status": "ok",
        "backend": "ok",
        "gpu": gpu_status,
        "cuda_available": cuda_available,
        "gpu_name": gpu_name,
        "vram_mb": int(vram_mb),
        "torch_cuda": torch_cuda,
        "ollama": ollama_status,
        "environment": config.env,
        "mock_mode": config.get("app.mock_mode", False),
        "providers": {
            "generation": registry.list_providers(ProviderType.GENERATION),
            "vision": registry.list_providers(ProviderType.VISION)
        }
    }

@router.post("/gc")
async def trigger_garbage_collector(min_age_seconds: float = 600.0, _ = Depends(verify_admin)):
    from core.database.session import AsyncSessionLocal
    from core.storage.garbage_collector import StorageGarbageCollector
    from core.config.manager import ConfigManager

    config = ConfigManager.get_instance()
    storage_root = config.get("storage.root", "data")

    gc = StorageGarbageCollector(AsyncSessionLocal, storage_root=storage_root)
    purged_count = await gc.collect_garbage(min_age_seconds=min_age_seconds)

    return {
        "status": "success",
        "purged_files_count": purged_count
    }
