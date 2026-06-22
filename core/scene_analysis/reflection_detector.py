import os
from typing import Any
from pydantic import BaseModel, Field
from PIL import Image
import numpy as np

from core.logging.logger import get_logger

logger = get_logger()


class ReflectionAnalysisResult(BaseModel):
    mirrors_detected: bool = False
    glossy_floors: bool = False
    reflective_glass: bool = False
    chrome_detected: bool = False
    has_reflection_hazard: bool = False
    suggested_strength_cap: float = 1.0
    controlnet_weight_override: float = 1.0
    use_conservative_mode: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReflectionDetector:
    """
    Detects mirrors, glass walls, glossy floors, and chrome reflections.
    Adjusts pipeline parameters to protect reflection geometry.
    """

    async def detect_reflections(self, image_path: str, objects_data: list[dict[str, Any]]) -> ReflectionAnalysisResult:
        if not os.path.exists(image_path):
            return ReflectionAnalysisResult()

        mirrors_detected = False
        reflective_glass = False
        chrome_detected = False
        glossy_floors = False

        # 1. Анализируем детекции объектов
        for obj in objects_data:
            label = obj.get("label", "").lower()
            if label in ("mirror", "mirror glass", "looking glass"):
                mirrors_detected = True
            elif label in ("window", "windowpane", "glass wall", "glass door", "shower screen"):
                # Крупные стеклянные перегородки/окна
                reflective_glass = True
            elif label in ("faucet", "sink", "handle", "metal knob"):
                # Металлические хромированные детали
                chrome_detected = True

        # Image-based reflection analysis is removed to reduce CPU/IO overhead.
        pass

        # 3. Принятие решений о защите
        has_reflection_hazard = mirrors_detected or glossy_floors or reflective_glass or chrome_detected
        
        suggested_strength_cap = 1.0
        controlnet_weight_override = 1.0
        use_conservative_mode = False

        if has_reflection_hazard:
            use_conservative_mode = True
            
            if mirrors_detected:
                # Зеркала требуют максимальной жесткости, так как диффузия легко ломает отражение
                suggested_strength_cap = 0.55
                controlnet_weight_override = 1.25
            elif reflective_glass:
                # Стекло/окна
                suggested_strength_cap = 0.65
                controlnet_weight_override = 1.15
            elif glossy_floors:
                # Глянцевый пол
                suggested_strength_cap = 0.70
                controlnet_weight_override = 1.10
            else:
                # Хром
                suggested_strength_cap = 0.75
                controlnet_weight_override = 1.05

        return ReflectionAnalysisResult(
            mirrors_detected=mirrors_detected,
            glossy_floors=glossy_floors,
            reflective_glass=reflective_glass,
            chrome_detected=chrome_detected,
            has_reflection_hazard=has_reflection_hazard,
            suggested_strength_cap=suggested_strength_cap,
            controlnet_weight_override=controlnet_weight_override,
            use_conservative_mode=use_conservative_mode,
            metadata={
                "mirrors": mirrors_detected,
                "glass": reflective_glass,
                "chrome": chrome_detected,
                "glossy_floors": glossy_floors
            }
        )
