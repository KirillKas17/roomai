from abc import ABC, abstractmethod

from api.dto.models import PipelineStage, TaskDTO
from core.pipeline.context import PipelineContext


class BaseStageHandler(ABC):
    stage: PipelineStage

    @abstractmethod
    async def run(self, ctx: PipelineContext, task: TaskDTO) -> None:
        pass
