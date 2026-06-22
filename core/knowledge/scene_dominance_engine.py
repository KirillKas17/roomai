import json
from typing import Any
from core.logging.logger import get_logger

logger = get_logger()

# Hospitality material dominance rules
HOSPITALITY_MATERIAL_WEIGHTS = {
    "hotel": {"marble": 0.9, "carpet": 0.6, "brass": 0.4, "velvet": 0.3, "steel": 0.5, "glass": 0.4},
    "boutique_hotel": {"wood": 0.8, "velvet": 0.7, "brass": 0.6, "marble": 0.5, "glass": 0.4},
    "resort": {"teak": 0.9, "bamboo": 0.85, "rattan": 0.7, "linen": 0.6, "natural_stone": 0.5},
    "villa": {"marble": 0.8, "stone": 0.85, "wood": 0.7, "plaster": 0.6, "ironwork": 0.5},
    "chalet": {"wood": 0.95, "stone": 0.85, "leather": 0.6, "furs": 0.5, "iron": 0.4},
    "spa": {"stone": 0.9, "wood": 0.75, "linen": 0.6, "glass": 0.5, "bamboo": 0.5},
    "penthouse": {"marble": 0.9, "steel": 0.7, "glass": 0.8, "leather": 0.6},
    "luxury": {"marble": 0.9, "brass": 0.7, "velvet": 0.6, "wood": 0.6, "glass": 0.5},
}

# Geographic material dominance rules
GEOGRAPHIC_MATERIAL_WEIGHTS = {
    "bali": {"teak": 0.95, "bamboo": 0.9, "natural_stone": 0.8, "rattan": 0.7, "linen": 0.6},
    "alps": {"wood": 0.95, "stone": 0.85, "furs": 0.6, "wool": 0.5, "iron": 0.4},
    "tuscany": {"stone": 0.9, "wood": 0.8, "terracotta": 0.75, "iron": 0.5, "plaster": 0.6},
    "japan": {"wood": 0.9, "bamboo": 0.8, "stone": 0.75, "paper": 0.6, "tatami": 0.5},
    "scandinavia": {"light_wood": 0.95, "wool": 0.7, "linen": 0.8, "leather": 0.5, "glass": 0.6, "wood": 0.7},
    "mediterranean": {"stone": 0.9, "stucco": 0.8, "wood": 0.75, "terra_cotta": 0.7, "iron": 0.5},
}

# Lighting weights
LIGHTING_WEIGHTS = {
    "natural_daylight": 0.95,
    "warm_ambient": 0.9,
    "cool_ambient": 0.85,
    "bright": 0.9,
    "warm_tropical": 0.9,
    "filtered_sunlight": 0.85,
    "firelight": 0.8,
    "candle": 0.75,
    "soft_ambient": 0.7,
    "ambient": 0.6,
    "natural_maximization": 0.85,
}

DEFAULT_MATERIAL_WEIGHTS = {"marble": 0.8, "wood": 0.7, "stone": 0.7, "glass": 0.5, "metal": 0.4}
DEFAULT_SECONDARY_WEIGHTS = {"linen": 0.6, "plaster": 0.5, "leather": 0.5, "copper": 0.5}
DEFAULT_ACCENT_WEIGHTS = {"brass": 0.4, "rattan": 0.4, "velvet": 0.4, "furs": 0.3}

class SceneDominanceEngine:
    def __init__(self):
        pass

    def compute_dominance(self, hierarchy: dict) -> dict:
        dominance = {
            "visual_dominance": {
                "core_identity": 1.0,
                "materials_primary": 0.85,
                "materials_secondary": 0.6,
                "materials_accent": 0.3,
                "lighting_primary": 0.95,
                "lighting_secondary": 0.5,
                "atmosphere_core": 0.9,
                "atmosphere_supporting": 0.4,
            },
            "material_weights": {},
            "dominant_material": None,
            "dominant_lighting": None,
            "conflicts_resolved": [],
        }
        
        # 1. Resolve conflicts first to clean the hierarchy graph
        core_identity = hierarchy.get("core_identity", [])
        conflicts = self._resolve_conflicts(core_identity, hierarchy)
        dominance["conflicts_resolved"] = conflicts

        # 2. Extract cleaned hierarchy elements
        core_identity = hierarchy.get("core_identity", [])
        materials_primary = hierarchy.get("materials_primary", [])
        materials_secondary = hierarchy.get("materials_secondary", [])
        materials_accent = hierarchy.get("materials_accent", [])
        lighting_primary = hierarchy.get("lighting_primary", [])
        lighting_secondary = hierarchy.get("lighting_secondary", [])
        
        hospitality = self._extract_hospitality(core_identity)
        geographic = self._extract_geographic(core_identity)
        
        # Weight materials based on hospitality + geographic rules
        all_materials = materials_primary + materials_secondary + materials_accent
        weighted_materials = self._weight_materials(all_materials, hospitality, geographic)
        dominance["material_weights"] = weighted_materials
        
        # Find dominant material
        if weighted_materials:
            max_weight = max(weighted_materials.values())
            for mat, w in sorted(weighted_materials.items(), key=lambda x: -x[1]):
                if w >= 0.8:
                    dominance["dominant_material"] = mat
                    break
        
        # Weight lighting
        all_lighting = lighting_primary + lighting_secondary
        weighted_lighting = {}
        for l in all_lighting:
            l_lower = l.lower()
            weighted_lighting[l] = LIGHTING_WEIGHTS.get(l_lower, 0.6)
        dominance["lighting_weights"] = weighted_lighting
        
        if weighted_lighting:
            max_w = max(weighted_lighting.values())
            for l, w in sorted(weighted_lighting.items(), key=lambda x: -x[1]):
                if w >= 0.8:
                    dominance["dominant_lighting"] = l
                    break

        self._log(hierarchy, dominance)
        return dominance

    def _extract_hospitality(self, core_identity: list) -> str | None:
        for item in core_identity:
            item_lower = item.lower()
            for h in HOSPITALITY_MATERIAL_WEIGHTS:
                if h in item_lower or item_lower in h:
                    return h
        return None

    def _extract_geographic(self, core_identity: list) -> str | None:
        for item in core_identity:
            item_lower = item.lower()
            for g in GEOGRAPHIC_MATERIAL_WEIGHTS:
                if g in item_lower or item_lower in g:
                    return g
        return None

    def _weight_materials(self, materials: list, hospitality: str | None, geographic: str | None) -> dict:
        weights = {}
        
        for m in materials:
            m_lower = m.lower().strip()
            
            if m in weights:
                continue
            
            # Check hospitality weights first
            if hospitality and hospitality in HOSPITALITY_MATERIAL_WEIGHTS:
                for k, w in HOSPITALITY_MATERIAL_WEIGHTS[hospitality].items():
                    if k in m_lower:
                        weights[m] = w
                        break
                else:
                    # Check geographic weights if hospitality doesn't match
                    if geographic and geographic in GEOGRAPHIC_MATERIAL_WEIGHTS:
                        for k, w in GEOGRAPHIC_MATERIAL_WEIGHTS[geographic].items():
                            if k in m_lower:
                                weights[m] = w * 0.9
                                break
                        else:
                            weights[m] = DEFAULT_MATERIAL_WEIGHTS.get(m_lower, 0.5)
            elif geographic and geographic in GEOGRAPHIC_MATERIAL_WEIGHTS:
                for k, w in GEOGRAPHIC_MATERIAL_WEIGHTS[geographic].items():
                    if k in m_lower:
                        weights[m] = w
                        break
                else:
                    weights[m] = DEFAULT_MATERIAL_WEIGHTS.get(m_lower, 0.5)
            else:
                weights[m] = DEFAULT_MATERIAL_WEIGHTS.get(m_lower, 0.5)
        
        return weights

    def _resolve_conflicts(self, core_identity: list, hierarchy: dict) -> list:
        conflicts = []
        
        # 1. Hospitality conflicts
        hosp_types = []
        for item in core_identity:
            item_lower = item.lower()
            for h in HOSPITALITY_MATERIAL_WEIGHTS:
                if h in item_lower and h not in hosp_types:
                    hosp_types.append(h)
        if len(hosp_types) > 1:
            kept = hosp_types[0]
            dropped = hosp_types[1:]
            conflicts.append(f"Dropped conflicting hospitality types: {dropped}, kept: {kept}")
            # Clean from hierarchy
            for key in ["core_identity", "secondary_identity"]:
                hierarchy[key] = [x for x in hierarchy.get(key, []) if not any(d in x.lower() for d in dropped)]

        # Helpers to check presence of words in hierarchy
        def has_any(words, keys):
            for k in keys:
                for item in hierarchy.get(k, []):
                    item_lower = item.lower()
                    if any(w in item_lower for w in words):
                        return True
            return False

        def remove_all(words, keys):
            import re
            for k in keys:
                new_list = []
                for x in hierarchy.get(k, []):
                    x_clean = x
                    for w in words:
                        x_clean = re.sub(rf"\b{w}\w*\b", "", x_clean, flags=re.IGNORECASE)
                    x_clean = re.sub(r"\s+", " ", x_clean).strip()
                    x_clean = re.sub(r",\s*,", ",", x_clean).strip(" ,")
                    if x_clean:
                        new_list.append(x_clean)
                hierarchy[k] = new_list

        # 2. Style conflicts: minimalist vs maximalist
        style_keys = ["core_identity", "secondary_identity", "atmosphere_core", "atmosphere_supporting"]
        if has_any(["minimalist", "minimal"], style_keys) and has_any(["maximalist", "maximal"], style_keys):
            remove_all(["maximalist", "maximal"], style_keys)
            conflicts.append("Dropped conflicting style: maximalist, kept: minimalist")

        # 3. Style conflicts: modern vs rustic
        if has_any(["modern", "contemporary"], style_keys) and has_any(["rustic", "country", "classic"], style_keys):
            remove_all(["rustic", "country", "classic"], style_keys)
            conflicts.append("Dropped conflicting style: rustic, kept: modern")

        # 4. Style conflicts: industrial vs luxury / spa
        if has_any(["industrial", "loft"], style_keys) and (has_any(["luxury", "premium"], style_keys) or has_any(["spa", "wellness"], style_keys)):
            remove_all(["industrial", "loft"], style_keys)
            conflicts.append("Dropped conflicting style: industrial, kept: spa")

        # 5. Budget conflicts: luxury vs budget
        if has_any(["luxury", "premium", "high_end"], style_keys) and has_any(["budget", "economy", "cheap"], style_keys):
            remove_all(["budget", "economy", "cheap"], style_keys)
            conflicts.append("Dropped conflicting budget level: budget, kept: luxury")

        # 6. Lighting / mood conflicts: dark moody vs bright
        lighting_keys = ["lighting_primary", "lighting_secondary", "atmosphere_core", "atmosphere_supporting", "secondary_identity", "core_identity"]
        if has_any(["dark", "moody", "shadows"], lighting_keys) and has_any(["bright", "light", "daylight"], lighting_keys):
            remove_all(["bright", "light", "daylight"], lighting_keys)
            conflicts.append("Dropped conflicting lighting/mood: bright, kept: dark_moody")
            
        return conflicts

    def _log(self, hierarchy: dict, dominance: dict):
        logger.debug(f"SCENE_DOMINANCE_TRACE: {json.dumps({'input_core': hierarchy.get('core_identity', [])[:3], 'output': {'dominant_material': dominance.get('dominant_material'), 'dominant_lighting': dominance.get('dominant_lighting'), 'conflicts': dominance.get('conflicts_resolved', [])}}, ensure_ascii=False)}")