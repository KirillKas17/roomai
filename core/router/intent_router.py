from enum import Enum
from typing import Any

from pydantic import BaseModel


class UserIntent(str, Enum):
    FULL_REDESIGN = "full_redesign"
    REPLACE_OBJECT = "replace_object"
    REMOVE_OBJECT = "remove_object"
    RECOLOR_OBJECT = "recolor_object"
    IMPROVE_LIGHTING = "improve_lighting"
    ADD_DECOR = "add_decor"
    CHANGE_STYLE = "change_style"
    CINEMATIC_REDESIGN = "cinematic_redesign"

class PipelineConfig(BaseModel):
    pipeline_type: str  # 'inpaint', 'img2img', 'controlnet_inpaint'
    preserve_geometry: bool
    mask_strategy: str  # 'manual', 'auto_object', 'full'
    strength: float
    guidance_scale: float
    provider_name: str  # 'sdxl_inpaint', 'juggernaut', 'realvis', 'flux'
    params: dict[str, Any] = {}

class IntentRouter:
    @staticmethod
    def route(intent: str, object_type: str | None = None) -> PipelineConfig:
        intent = intent.lower()
        
        if intent == UserIntent.FULL_REDESIGN:
            return PipelineConfig(
                pipeline_type="controlnet_inpaint",
                preserve_geometry=True,
                mask_strategy="full",
                strength=0.85,
                guidance_scale=6.0,
                provider_name="juggernaut"
            )
        
        if intent == UserIntent.CINEMATIC_REDESIGN:
            return PipelineConfig(
                pipeline_type="img2img",
                preserve_geometry=True,
                mask_strategy="full",
                strength=0.80,
                guidance_scale=6.0,
                provider_name="flux"
            )

        if intent == UserIntent.REPLACE_OBJECT:
            return PipelineConfig(
                pipeline_type="inpaint",
                preserve_geometry=False,
                mask_strategy="auto_object",
                strength=1.0,
                guidance_scale=6.0,
                provider_name="sdxl_inpaint"
            )
            
        if intent == UserIntent.REMOVE_OBJECT:
            return PipelineConfig(
                pipeline_type="inpaint",
                preserve_geometry=False,
                mask_strategy="auto_object",
                strength=1.0,
                guidance_scale=6.0,
                provider_name="sdxl_inpaint"
            )
            
        if intent == UserIntent.CHANGE_STYLE:
            return PipelineConfig(
                pipeline_type="img2img",
                preserve_geometry=True,
                mask_strategy="full",
                strength=0.5,
                guidance_scale=6.0,
                provider_name="juggernaut"
            )
            
        if intent == UserIntent.RECOLOR_OBJECT:
            return PipelineConfig(
                pipeline_type="inpaint",
                preserve_geometry=True,
                mask_strategy="auto_object",
                strength=0.6,
                guidance_scale=6.0,
                provider_name="sdxl_inpaint"
            )

        # Default fallback
        return PipelineConfig(
            pipeline_type="inpaint",
            preserve_geometry=True,
            mask_strategy="manual",
            strength=0.75,
            guidance_scale=6.0,
            provider_name="sdxl_inpaint"
        )
