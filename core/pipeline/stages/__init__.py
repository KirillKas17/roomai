from api.dto.models import PipelineStage
from core.pipeline.stages.base import BaseStageHandler
from core.pipeline.stages.complete import CompleteStage
from core.pipeline.stages.create_version import CreateVersionStage
from core.pipeline.stages.generation_stage import GenerationStage
from core.pipeline.stages.mask_prepare import MaskPrepareStage
from core.pipeline.stages.postprocess import PostprocessStage
from core.pipeline.stages.prepare_depth import PrepareDepthStage
from core.pipeline.stages.preprocess import PreprocessStage
from core.pipeline.stages.prompt_parse import PromptParseStage
from core.pipeline.stages.save_results import SaveResultsStage

STAGE_HANDLERS: dict[PipelineStage, BaseStageHandler] = {
    PipelineStage.PREPROCESS: PreprocessStage(),
    PipelineStage.PROMPT_PARSE: PromptParseStage(),
    PipelineStage.PREPARE_DEPTH: PrepareDepthStage(),
    PipelineStage.MASK_PREPARE: MaskPrepareStage(),
    PipelineStage.GENERATION: GenerationStage(),
    PipelineStage.POSTPROCESS: PostprocessStage(),
    PipelineStage.SAVE_RESULTS: SaveResultsStage(),
    PipelineStage.CREATE_VERSION: CreateVersionStage(),
    PipelineStage.COMPLETE: CompleteStage(),
}


def get_stage_handler(stage: PipelineStage) -> BaseStageHandler:
    handler = STAGE_HANDLERS.get(stage)
    if not handler:
        raise ValueError(f"No handler for stage {stage}")
    return handler
