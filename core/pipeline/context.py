from dataclasses import dataclass
from typing import Any

from core.config.manager import ConfigManager
from core.events.dispatcher import EventDispatcher
from core.logging.logger import get_logger
from core.observability.metrics import MetricsCollector
from core.providers.registry import ProviderRegistry
from core.scene_analysis.analyzer import SceneAnalyzer
from core.storage.asset_manager import AssetManager


@dataclass
class PipelineContext:
    dispatcher: EventDispatcher
    config: ConfigManager
    registry: ProviderRegistry
    metrics: MetricsCollector
    analyzer: SceneAnalyzer
    asset_manager: AssetManager
    session_factory: Any
    adaptation_limits: dict[str, Any] = None

    @classmethod
    def create(
        cls,
        dispatcher: EventDispatcher,
        session_factory: Any,
    ) -> "PipelineContext":
        return cls(
            dispatcher=dispatcher,
            config=ConfigManager.get_instance(),
            registry=ProviderRegistry.get_instance(),
            metrics=MetricsCollector.get_instance(),
            analyzer=SceneAnalyzer(),
            asset_manager=AssetManager.get_instance(),
            session_factory=session_factory,
        )

    def logger_for(self, task_id: str, trace_id: str):
        return get_logger(trace_id=trace_id, task_id=task_id)
