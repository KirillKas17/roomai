import json
from typing import Any
from core.logging.logger import get_logger
from core.providers.design_reasoner_provider import DesignIntentProfile
from core.knowledge.knowledge_base import KnowledgeBase
from core.knowledge.concept_normalizer import SemanticConceptNormalizer

logger = get_logger()

class KnowledgeEnricher:
    def __init__(self):
        self._kb = KnowledgeBase.get_instance()
        self._normalizer = SemanticConceptNormalizer()

    def enrich(self, profile: DesignIntentProfile, user_prompt: str = "") -> DesignIntentProfile:
        # Normalize concepts first
        profile_dict = profile.model_dump()
        normalized = self._normalizer.normalize(profile_dict, user_prompt)
        
        enriched = {
            "room_type": profile.room_type,
            "style_hint": profile.style_hint,
            "lifestyle": list(profile.lifestyle),
            "emotion": list(profile.emotion),
            "hospitality_inspiration": normalized["hospitality_inspiration"],
            "geographic_inspiration": normalized["geographic_inspiration"],
            "luxury_level": profile.luxury_level,
            "materials": list(profile.materials),
            "lighting": list(profile.lighting),
            "color_palette": list(profile.color_palette),
            "architectural_language": list(profile.architectural_language),
            "atmosphere": list(profile.atmosphere),
            "design_goal": profile.design_goal,
            "confidence": profile.confidence,
        }

        # Enrich from hospitality archetypes
        for arch_key in normalized["hospitality_inspiration"]:
            arch_data = self._kb.get("hospitality_archetypes", arch_key)
            if arch_data:
                self._merge_enrichment(enriched, arch_data)
                self._log_enrichment("hospitality", arch_key, arch_data)

        # Enrich from geographic profiles
        for geo in normalized["geographic_inspiration"]:
            geo_data = self._kb.get("geographic_profiles", geo.lower())
            if geo_data:
                self._merge_enrichment(enriched, geo_data)
                self._log_enrichment("geographic", geo, geo_data)

        return DesignIntentProfile(**enriched)

    def _merge_enrichment(self, target: dict, source: dict):
        for key in ["materials", "lighting", "color_palette", "architectural_language", "atmosphere"]:
            if key in source and isinstance(source[key], list):
                for item in source[key]:
                    if item not in target.get(key, []):
                        target[key].append(item)

    def _log_enrichment(self, domain: str, key: str, data: dict):
        trace = {
            "detected_archetype": f"{domain}:{key}",
            "injected_materials": data.get("materials", []),
            "injected_lighting": data.get("lighting", []),
            "injected_atmosphere": data.get("atmosphere", []),
        }
        logger.debug(f"KNOWLEDGE_ENRICHMENT_TRACE: {json.dumps(trace, ensure_ascii=False)}")