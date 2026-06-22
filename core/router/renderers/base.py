from abc import ABC, abstractmethod
from typing import Optional, Any
from core.router.delta_engine import SceneDelta

class BaseProviderRenderer(ABC):
    @abstractmethod
    def render(self, delta: SceneDelta) -> str:
        """Convert the SceneDelta into an optimal model prompt."""
        pass
