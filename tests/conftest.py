import os
from pathlib import Path
from core.config.manager import ConfigManager

for _k in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_HTTPX_PROXY"):
    if _k in os.environ:
        del os.environ[_k]

import uuid
db_uuid = uuid.uuid4().hex[:8]
TEST_DATABASE_URL = f"sqlite+aiosqlite:///./test_roomai_{db_uuid}.db"

# Cleanup stale test database
test_db_path = Path(f"./test_roomai_{db_uuid}.db")
if test_db_path.exists():
    try:
        test_db_path.unlink()
    except Exception:
        pass

# Force ConfigManager to point to the test database
config = ConfigManager.get_instance()
config.config.setdefault("database", {})["url"] = TEST_DATABASE_URL
config.config.setdefault("app", {})["mock_mode"] = False
config.config.setdefault("generation", {})["provider"] = "diffusers"
config.config.setdefault("queue", {})["provider"] = "local"

from core.config.loader import get_config
config_loader = get_config()
config_loader.config_dict.setdefault("database", {})["url"] = TEST_DATABASE_URL
config_loader.config_dict.setdefault("app", {})["mock_mode"] = False
config_loader.config_dict.setdefault("generation", {})["provider"] = "diffusers"
config_loader.config_dict.setdefault("queue", {})["provider"] = "local"

import pytest
import asyncio
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker
from core.database.models import Base
from core.providers.registry import ProviderRegistry, ProviderType
from providers.generation.local_basic_provider import LocalBasicProvider
from providers.vision.depth_provider import DepthProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.style_provider import StyleProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider

@pytest.fixture(scope="session")
def event_loop():
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
    yield loop
    loop.close()

@pytest.fixture(scope="session", autouse=True)
async def test_engine():
    engine = create_async_engine(TEST_DATABASE_URL, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()

    # Clean up test database file
    test_db_path = Path(f"./test_roomai_{db_uuid}.db")
    if test_db_path.exists():
        try:
            test_db_path.unlink()
        except Exception:
            pass

@pytest.fixture
async def db_session(test_engine):
    async_session = sessionmaker(
        test_engine, class_=AsyncSession, expire_on_commit=False
    )
    async with async_session() as session:
        # Clean all tables to enforce isolation for tests that call commit()
        for table in reversed(Base.metadata.sorted_tables):
            await session.execute(table.delete())
        await session.commit()

        yield session
        # Rollback to keep tests isolated
        await session.rollback()

@pytest.fixture(autouse=True, scope="session")
def setup_providers():
    registry = ProviderRegistry.get_instance()
    storage_root = "data" # Use real data for now or a test one

    # Register basic/mock providers for general tests
    if "local_basic" not in registry.list_providers(ProviderType.GENERATION):
        registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root=storage_root), is_default=True)

    # Register real providers but they will be lazy loaded only if called
    from providers.generation.diffusers_provider import DiffusersProvider
    if "diffusers" not in registry.list_providers(ProviderType.GENERATION):
        registry.register(ProviderType.GENERATION, "diffusers", DiffusersProvider())

    if "depth" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "depth", DepthProvider())

    if "sam" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "sam", SAMProvider())

    from providers.vision.scene_classifier_provider import SceneClassifierProvider
    if "classifier" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())

    from providers.generation.controlnet_provider import ControlNetProvider
    if "controlnet" not in registry.list_providers(ProviderType.GENERATION):
        registry.register(ProviderType.GENERATION, "controlnet", ControlNetProvider())

    if "segmentation" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())

    if "style" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "style", StyleProvider())

    from providers.generation.horde_provider import AIHordeProvider
    if "horde" not in registry.list_providers(ProviderType.GENERATION):
        registry.register(ProviderType.GENERATION, "horde", AIHordeProvider())

    from providers.generation.huggingface_provider import HuggingFaceProvider
    if "huggingface" not in registry.list_providers(ProviderType.GENERATION):
        registry.register(ProviderType.GENERATION, "huggingface", HuggingFaceProvider())

    if not registry.list_providers(ProviderType.LLM):
        from providers.llm.ollama_provider import OllamaProvider
        from providers.llm.openrouter_provider import OpenRouterProvider
        from providers.llm.fallback_provider import FallbackLLMProvider
        from core.providers.ollama_design_reasoner import OllamaDesignReasoner
        ollama = OllamaProvider(base_url="http://localhost:11434", model="llama3.1:8b-instruct-q4_0")
        design_reasoner = OllamaDesignReasoner(base_url="http://localhost:11434", model="qwen3.5:9b")
        openrouter = OpenRouterProvider()
        registry.register(ProviderType.LLM, "ollama", ollama)
        registry.register(ProviderType.LLM, "ollama_design_reasoner", design_reasoner)
        registry.register(ProviderType.LLM, "openrouter", openrouter)
        registry.register(
            ProviderType.LLM,
            "fallback",
            FallbackLLMProvider(primary=openrouter, secondary=ollama),
            is_default=True,
        )

@pytest.fixture(autouse=True)
def mock_settings(monkeypatch):
    """Ensure tests don't write to real data folders where possible."""
    # We need to be careful with paths. If we use data/test_run,
    # we must ensure AssetManager uses it too.
    pass

@pytest.fixture(autouse=True, scope="session")
async def cleanup_lifecycle_manager(event_loop):
    yield
    try:
        from core.generation.lifecycle_manager import ModelLifecycleManager
        await ModelLifecycleManager.get_instance().cleanup()
    except Exception:
        pass
