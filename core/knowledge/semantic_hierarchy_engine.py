import json
from typing import Any
from core.logging.logger import get_logger

logger = get_logger()

# Material priority categories
PRIMARY_MATERIALS = {"marble", "wood", "stone", "glass", "metal", "steel", "brass"}
SECONDARY_MATERIALS = {"linen", "plaster", "ironwork", "leather", "copper", "bronze"}
ACCENT_MATERIALS = {"rattan", "wicker", "brass_details", "ceramics", "velvet", "furs", "tatami"}

# Lighting priority categories
PRIMARY_LIGHTING = {"natural_daylight", "warm_ambient", "cool_ambient", "bright", "natural"}
SECONDARY_LIGHTING = {"ambient", "accent", "task", "soft", "dimmed", "candle"}

# Atmosphere primary (from KB)
ATMOSPHERE_PRIMARY = {"resort", "mountain", "rustic_elegant", "serene"}

class SemanticHierarchyEngine:
    def __init__(self):
        pass

    def structure(self, profile_dict: dict) -> dict:
        hierarchy = {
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
        }

        # Core identity: hospitality + geographic + style
        hospitality = profile_dict.get("hospitality_inspiration", [])
        geographic = profile_dict.get("geographic_inspiration", [])
        style_hint = profile_dict.get("style_hint", "")
        
        # Normalize hospitality to canonical
        for h in hospitality:
            canonical = self._normalize_hospitality(h)
            if canonical and canonical not in hierarchy["core_identity"]:
                hierarchy["core_identity"].append(canonical)
        
        for g in geographic:
            if g and g not in hierarchy["core_identity"]:
                hierarchy["core_identity"].append(g)
        
        if style_hint and style_hint.lower() not in [h.lower() for h in hierarchy["core_identity"]]:
            hierarchy["core_identity"].append(style_hint.lower())

        # Secondary identity: emotion + lifestyle + design_goal
        emotion = profile_dict.get("emotion", [])
        lifestyle = profile_dict.get("lifestyle", [])
        design_goal = profile_dict.get("design_goal", "")
        
        hierarchy["secondary_identity"].extend(emotion + lifestyle)
        if design_goal and design_goal not in hierarchy["secondary_identity"]:
            hierarchy["secondary_identity"].append(design_goal)

        # Material stratification
        materials = profile_dict.get("materials", [])
        for m in materials:
            m_lower = m.lower()
            if m_lower in PRIMARY_MATERIALS or any(p in m_lower for p in PRIMARY_MATERIALS):
                if m_lower not in [x.lower() for x in hierarchy["materials_primary"]]:
                    hierarchy["materials_primary"].append(m)
            elif m_lower in SECONDARY_MATERIALS or any(s in m_lower for s in SECONDARY_MATERIALS):
                if m_lower not in [x.lower() for x in hierarchy["materials_secondary"]]:
                    hierarchy["materials_secondary"].append(m)
            else:
                if m_lower not in [x.lower() for x in hierarchy["materials_accent"]]:
                    hierarchy["materials_accent"].append(m)

        # Lighting stratification
        lighting = profile_dict.get("lighting", [])
        for l in lighting:
            l_lower = l.lower()
            if l_lower in PRIMARY_LIGHTING or any(p in l_lower for p in PRIMARY_LIGHTING):
                if l_lower not in [x.lower() for x in hierarchy["lighting_primary"]]:
                    hierarchy["lighting_primary"].append(l)
            else:
                if l_lower not in [x.lower() for x in hierarchy["lighting_secondary"]]:
                    hierarchy["lighting_secondary"].append(l)

        # Atmosphere stratification
        atmosphere = profile_dict.get("atmosphere", [])
        for a in atmosphere:
            a_lower = a.lower()
            if a_lower in ATMOSPHERE_PRIMARY or any(p in a_lower for p in ATMOSPHERE_PRIMARY):
                if a_lower not in [x.lower() for x in hierarchy["atmosphere_core"]]:
                    hierarchy["atmosphere_core"].append(a)
            else:
                if a_lower not in [x.lower() for x in hierarchy["atmosphere_supporting"]]:
                    hierarchy["atmosphere_supporting"].append(a)

        # Architectural elements
        arch_lang = profile_dict.get("architectural_language", [])
        hierarchy["architectural_elements"].extend(arch_lang)

        self._log(hierarchy)
        return hierarchy

    def _normalize_hospitality(self, h: str) -> str | None:
        h_lower = h.lower().strip()
        if h_lower in ("hotel", "lodging", "accommodation"):
            return "hotel"
        if h_lower in ("boutique", "boutique_hotel", "luxury boutique"):
            return "boutique_hotel"
        if h_lower in ("resort", "vacation", "beach"):
            return "resort"
        if h_lower in ("villa", "mansion", "estate"):
            return "villa"
        if h_lower in ("chalet", "mountain", "alpine"):
            return "chalet"
        if h_lower in ("spa", "wellness", "spa retreat"):
            return "spa"
        if h_lower in ("penthouse", "skyscraper"):
            return "penthouse"
        return None

    def _log(self, hierarchy: dict):
        logger.debug(f"SEMANTIC_HIERARCHY_TRACE: {json.dumps(hierarchy, ensure_ascii=False)}")