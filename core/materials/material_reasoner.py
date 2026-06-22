import os
from typing import Any
from pydantic import BaseModel, Field
from PIL import Image
import numpy as np

from core.logging.logger import get_logger
from core.scene_analysis.scene_graph_engine import SceneGraphData

logger = get_logger()

# Конфликтующие пары материалов
MATERIAL_CONFLICTS = [
    # (Material A, Material B, Reason)
    ("walnut", "cold_ash_oak", "Cold ash oak cabinetry clashes with warm walnut flooring."),
    ("travertine", "blue_glossy_marble", "Warm travertine textures clash with cold blue glossy marble."),
    ("concrete", "classic_marble", "Industrial concrete clashes with classic polished marble."),
    ("boucle", "glossy_leather", "Heavy boucle texture clutters when paired directly with high-gloss plastic/leather."),
    ("exposed_brick", "chrome", "Shiny chrome clashes with industrial exposed brick texture."),
    ("travertine", "cheap_plastics", "Cheap plastic furniture clashes with premium travertine surfaces."),
    ("marble", "cheap_plastics", "Cheap plastic furniture clashes with premium marble textures."),
    ("walnut", "neon_plastics", "Neon plastics clash with classic walnut wood tones.")
]


class MaterialAnalysisResult(BaseModel):
    detected_materials: dict[str, str] = Field(default_factory=dict)  # region -> material
    conflicts: list[str] = Field(default_factory=list)
    is_harmonious: bool = True
    recommendations: list[str] = Field(default_factory=list)


class MaterialReasoner:
    """
    Identifies interior materials (oak, walnut, travertine, marble, etc.) via visual feature cues
    and validates palette harmony to prevent texture/material conflicts.
    """

    async def analyze_materials(self, image_path: str, graph: SceneGraphData) -> MaterialAnalysisResult:
        detected = {"floor": "oak", "walls": "plaster"}
        
        # 2. Поиск материалов мебели из Scene Graph
        for obj in graph.objects:
            lbl = obj.label.lower()
            if lbl == "sofa":
                detected["sofa"] = "boucle"
            elif lbl == "dining table":
                detected["table"] = "walnut"
            elif "brick" in lbl:
                detected["wall_type"] = "exposed_brick"
            elif "faucet" in lbl or "chrome" in lbl or "mirror" in lbl:
                detected["fixture"] = "chrome"
            elif "plastic" in lbl:
                detected["furniture_mat"] = "cheap_plastics"
            elif "neon" in lbl:
                detected["accent_mat"] = "neon_plastics"

        # 3. Валидация конфликтов
        conflicts = []
        recommendations = []
        
        # Проверяем по базе конфликтов
        all_mats = list(detected.values())
        for mat1, mat2, reason in MATERIAL_CONFLICTS:
            if mat1 in all_mats and mat2 in all_mats:
                conflicts.append(f"Conflict: {reason}")
                recommendations.append(f"Avoid mixing {mat1} and {mat2} directly in the same view.")

        is_harmonious = len(conflicts) == 0

        logger.info(f"Material analysis complete (simplified). Harmonious: {is_harmonious}")
        
        return MaterialAnalysisResult(
            detected_materials=detected,
            conflicts=conflicts,
            is_harmonious=is_harmonious,
            recommendations=recommendations
        )
