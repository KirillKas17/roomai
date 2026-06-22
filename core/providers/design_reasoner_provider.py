from abc import ABC, abstractmethod
from typing import Any
from pydantic import BaseModel, Field


class DesignIntentProfile(BaseModel):
    room_type: str = ""
    style_hint: str = ""
    lifestyle: list[str] = Field(default_factory=list)
    emotion: list[str] = Field(default_factory=list)
    hospitality_inspiration: list[str] = Field(default_factory=list)
    geographic_inspiration: list[str] = Field(default_factory=list)
    luxury_level: str = "medium"
    materials: list[str] = Field(default_factory=list)
    lighting: list[str] = Field(default_factory=list)
    color_palette: list[str] = Field(default_factory=list)
    architectural_language: list[str] = Field(default_factory=list)
    atmosphere: list[str] = Field(default_factory=list)
    design_goal: str = ""
    confidence: dict[str, float] = Field(default_factory=lambda: {
        "lifestyle": 0.0,
        "emotion": 0.0,
        "materials": 0.0,
        "hospitality": 0.0
    })
    hierarchical_data: dict[str, Any] = Field(default_factory=lambda: {
        "core_identity": [],
        "secondary_identity": [],
        "materials_primary": [],
        "materials_secondary": [],
        "materials_accent": [],
        "lighting_primary": [],
        "lighting_secondary": [],
        "atmosphere_core": [],
        "atmosphere_supporting": [],
        "architectural_elements": [],
        "stylistic_accents": [],
    })
    dominance_map: dict[str, Any] = Field(default_factory=lambda: {
        "visual_dominance": {},
        "material_weights": {},
        "dominant_material": None,
        "dominant_lighting": None,
        "conflicts_resolved": [],
    })

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump()


class DesignReasonerProvider(ABC):
    @abstractmethod
    async def analyze(self, user_prompt: str, context: dict[str, Any] | None = None) -> DesignIntentProfile:
        pass

    @abstractmethod
    async def get_model_info(self) -> dict[str, Any]:
        pass