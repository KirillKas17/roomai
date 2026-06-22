# Phase 16.6 Implementation - Semantic Concept Normalizer
# Creating Normalizer and Deduplicator

import json
from typing import Any
from core.logging.logger import get_logger

logger = get_logger()

# Canonical mappings
HOSPITALITY_CANONICAL = {
    "hotel": "hotel",
    "luxury hotel": "hotel",
    "boutique hotel": "boutique_hotel",
    "boutique-hotel": "boutique_hotel",
    "hotel inspired": "hotel",
    "resort": "resort",
    "resort style": "resort",
    "resort inspired": "resort",
    "villa": "villa",
    "private villa": "villa",
    "chalet": "chalet",
    "mountain chalet": "chalet",
    "alpine chalet": "chalet",
    "spa retreat": "spa",
    "spa": "spa",
    "penthouse": "penthouse",
}

GEOGRAPHIC_CANONICAL = {
    "bali": "bali",
    "balinese": "bali",
    "bali-inspired": "bali",
    "tuscan": "tuscany",
    "tuscany": "tuscany",
    "tuscan-inspired": "tuscany",
    "alpine": "alps",
    "alps": "alps",
    "japan": "japan",
    "japanese": "japan",
    "scandinavian": "scandinavia",
    "nordic": "scandinavia",
    "scandinavia": "scandinavia",
    "mediterranean": "mediterranean",
}

class SemanticConceptNormalizer:
    def __init__(self):
        self._hospitality_keys = list(HOSPITALITY_CANONICAL.keys())
        self._geographic_keys = list(GEOGRAPHIC_CANONICAL.keys())

    def normalize(self, profile_dict: dict, user_prompt: str = "") -> dict:
        normalized = {
            "hospitality_inspiration": list(profile_dict.get("hospitality_inspiration", [])),
            "geographic_inspiration": list(profile_dict.get("geographic_inspiration", [])),
        }

        # Extract from all fields
        text_sources = [
            profile_dict.get("style_hint", ""),
            profile_dict.get("design_goal", ""),
            " ".join(profile_dict.get("hospitality_inspiration", [])),
            " ".join(profile_dict.get("geographic_inspiration", [])),
            user_prompt,
        ]
        combined = " ".join(text_sources).lower()

        # Detect hospitality concepts (word-boundary matching)
        for key, canonical in HOSPITALITY_CANONICAL.items():
            if self._word_in_text(key, combined):
                if canonical not in normalized["hospitality_inspiration"]:
                    normalized["hospitality_inspiration"].append(canonical)

        # Detect geographic concepts (word-boundary matching)
        for key, canonical in GEOGRAPHIC_CANONICAL.items():
            if self._word_in_text(key, combined):
                if canonical not in normalized["geographic_inspiration"]:
                    normalized["geographic_inspiration"].append(canonical)

        self._log(trace_data={"detected_raw": {"combined": combined}, "normalized": normalized})
        return normalized

    def _log(self, trace_data: dict):
        logger.debug(f"NORMALIZATION_TRACE: {json.dumps(trace_data, ensure_ascii=False)}")

    def _word_in_text(self, word: str, text: str) -> bool:
        import re
        pattern = r'\b' + re.escape(word.lower()) + r'\b'
        return bool(re.search(pattern, text.lower()))