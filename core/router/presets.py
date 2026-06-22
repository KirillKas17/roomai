from typing import Any, List
from pydantic import BaseModel, Field


class StylePreset(BaseModel):
    name: str
    description: str = ""
    color_palette: str
    material_palette: str
    decor_hints: str
    lighting_profile: str
    composition_hints: str
    texture_hints: str
    forbidden_materials: List[str] = Field(default_factory=list)
    layout_rules: List[str] = Field(default_factory=list)

    def to_prompt_segment(self) -> str:
        """Compose the preset layers into a cohesive style prompt segment."""
        return (
            f"{self.name} style, color palette of {self.color_palette}, "
            f"materials like {self.material_palette}, {self.decor_hints}, "
            f"{self.lighting_profile}, {self.composition_hints}, {self.texture_hints}"
        )


from core.design_reasoning.semantic_style_reasoner import STYLE_PRESETS_DATA

STYLE_PRESETS: dict[str, StylePreset] = {}
for key, data in STYLE_PRESETS_DATA.items():
    STYLE_PRESETS[key] = StylePreset(
        name=data["name"],
        description=data.get("description", ""),
        color_palette=", ".join(data.get("colors", [])),
        material_palette=", ".join(data.get("materials", [])),
        decor_hints=data.get("decor_hints", ""),
        lighting_profile=data.get("lighting", ""),
        composition_hints=data.get("composition_hints", ""),
        texture_hints=data.get("texture_hints", ""),
        forbidden_materials=data.get("forbidden_materials", []),
        layout_rules=data.get("rules", [])
    )


def get_preset(name: str) -> StylePreset | None:
    name_norm = name.lower().strip()
    
    # Синонимы и отображения для обеспечения полной совместимости
    style_aliases = {
        "scandinavian": "scandinavian",
        "scandi": "scandinavian",
        "сканди": "scandinavian",
        "скандинавский": "scandinavian",
        
        "japandi": "japandi",
        "джапанди": "japandi",
        
        "minimalist": "minimal",
        "minimalism": "minimal",
        "minimal": "minimal",
        "минимализм": "minimal",
        
        "luxury": "luxury",
        "luxury_minimalism": "luxury",
        "люкс": "luxury",
        
        "loft": "loft",
        "soft_industrial": "loft",
        "лофт": "loft",
        
        "warm_modern": "warm_modern",
        "warm_contemporary": "warm_modern",
        "теплый_модерн": "warm_modern",
        
        "dark_modern": "dark_modern",
        "темный_модерн": "dark_modern",
        
        "cozy_natural": "cozy_natural",
        "эко": "cozy_natural",
        
        "hotel_style": "hotel_style",
        "отель": "hotel_style",
    }
    
    resolved_key = style_aliases.get(name_norm, name_norm)
    return STYLE_PRESETS.get(resolved_key)
