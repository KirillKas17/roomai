import json
from typing import Any
from core.logging.logger import get_logger

logger = get_logger()

class SemanticDeduplicator:
    def __init__(self):
        pass

    def deduplicate(self, profile_dict: dict) -> dict:
        deduped = dict(profile_dict)
        
        original_mats = profile_dict.get("materials", [])
        deduped["materials"] = self._collapse_materials(original_mats)
        deduped["lighting"] = self._deduplicate_exact(profile_dict.get("lighting", []))
        
        self._log(input_mats=original_mats, output_mats=deduped["materials"])
        return deduped

    def deduplicate_hierarchy(self, hierarchy: dict) -> dict:
        result = dict(hierarchy)
        
        if "materials_primary" in result:
            result["materials_primary"] = self._deduplicate_list_unique(result["materials_primary"])
        if "materials_secondary" in result:
            result["materials_secondary"] = self._deduplicate_list_unique(result["materials_secondary"])
        if "materials_accent" in result:
            result["materials_accent"] = self._deduplicate_list_unique(result["materials_accent"])
        if "lighting_primary" in result:
            result["lighting_primary"] = self._deduplicate_list_unique(result["lighting_primary"])
        if "lighting_secondary" in result:
            result["lighting_secondary"] = self._deduplicate_list_unique(result["lighting_secondary"])
        if "atmosphere_core" in result:
            result["atmosphere_core"] = self._deduplicate_list_unique(result["atmosphere_core"])
        if "atmosphere_supporting" in result:
            result["atmosphere_supporting"] = self._deduplicate_list_unique(result["atmosphere_supporting"])
        if "core_identity" in result:
            result["core_identity"] = self._deduplicate_list_unique(result["core_identity"])
        
        self._log_hierarchy(hierarchy, result)
        return result

    def _collapse_materials(self, items: list) -> list:
        seen = set()
        result = []
        has_natural_stone = False
        
        for item in items:
            if item.lower() in ("natural_stone", "natural stone"):
                has_natural_stone = True
        
        for item in items:
            item_lower = item.lower()
            
            if item_lower in ("natural_stone", "natural stone"):
                if "natural_stone" not in seen:
                    result.append("natural_stone")
                    seen.add("natural_stone")
                continue
            
            if item_lower == "stone" and has_natural_stone:
                continue
            
            if item_lower not in seen:
                result.append(item)
                seen.add(item_lower)
        
        return result

    def _deduplicate_exact(self, items: list) -> list:
        seen = set()
        result = []
        for item in items:
            item_lower = item.lower()
            if item_lower not in seen:
                result.append(item)
                seen.add(item_lower)
        return result

    def _deduplicate_list_unique(self, items: list) -> list:
        return self._deduplicate_exact(items)

    def _log(self, input_mats: list, output_mats: list):
        logger.debug(f"DEDUPLICATION_TRACE: {json.dumps({'input': input_mats, 'output': output_mats}, ensure_ascii=False)}")

    def _log_hierarchy(self, input_h: dict, output_h: dict):
        logger.debug(f"HIERARCHY_DEDUPLICATION_TRACE: {json.dumps({'input': input_h, 'output': output_h}, ensure_ascii=False)}")