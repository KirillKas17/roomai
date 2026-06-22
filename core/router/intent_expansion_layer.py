"""
INTENT EXPANSION LAYER

Responsibility:
- Convert raw user input + scene metadata into structured DESIGN BRIEF
- Normalize intent semantics
- Infer missing design dimensions from available context
- Fill structural gaps WITHOUT generating final prompt text
- Preserve original user intent exactly

This layer sits between Intent Parser and PromptComposer.
PromptComposer receives ONLY the structured brief and renders it into final prompt.
"""
from __future__ import annotations

import re
import hashlib
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.providers.design_reasoner_provider import DesignIntentProfile


class DesignDimension(str, Enum):
    MATERIALS = "materials"
    LIGHTING = "lighting"
    FURNITURE = "furniture_archetypes"
    ATMOSPHERE = "atmosphere_keywords"
    ARCHITECTURE = "architectural_constraints"
    COMPOSITION = "composition_rules"


@dataclass
class DesignBrief:
    normalized_intent: str
    inferred_style: str
    room_type: str

    materials_primary: list[str] = field(default_factory=list)
    materials_secondary: list[str] = field(default_factory=list)
    materials_accent: list[str] = field(default_factory=list)
    lighting_primary: list[str] = field(default_factory=list)
    lighting_secondary: list[str] = field(default_factory=list)
    atmosphere_core: list[str] = field(default_factory=list)
    atmosphere_supporting: list[str] = field(default_factory=list)
    core_identity: list[str] = field(default_factory=list)
    secondary_identity: list[str] = field(default_factory=list)
    architectural_elements: list[str] = field(default_factory=list)
    stylistic_accents: list[str] = field(default_factory=list)
    composition_rules: list[str] = field(default_factory=list)
    hierarchy_data: dict[str, Any] = field(default_factory=dict)
    dominance_map: dict[str, Any] = field(default_factory=dict)

    missing_information_filled: bool = False
    semantic_confidence_scores: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "normalized_intent": self.normalized_intent,
            "inferred_style": self.inferred_style,
            "room_type": self.room_type,
            "materials_primary": self.materials_primary,
            "materials_secondary": self.materials_secondary,
            "materials_accent": self.materials_accent,
            "lighting_primary": self.lighting_primary,
            "lighting_secondary": self.lighting_secondary,
            "atmosphere_core": self.atmosphere_core,
            "atmosphere_supporting": self.atmosphere_supporting,
            "core_identity": self.core_identity,
            "secondary_identity": self.secondary_identity,
            "architectural_elements": self.architectural_elements,
            "stylistic_accents": self.stylistic_accents,
            "composition_rules": self.composition_rules,
            "hierarchy_data": self.hierarchy_data,
            "dominance_map": self.dominance_map,
            "missing_information_filled": self.missing_information_filled,
            "semantic_confidence_scores": self.semantic_confidence_scores,
        }


@dataclass
class ExpansionInput:
    """Input to the Intent Expansion Layer."""
    raw_user_prompt: str
    detected_room_type: str | None = None
    detected_style: str | None = None
    scene_metadata: dict[str, Any] | None = None
    intent: str | None = None
    design_intent_profile: DesignIntentProfile | None = None


class IntentExpansionLayer:
    """
    Stateless expansion layer.
    Converts raw inputs into structured DesignBrief.
    """

    # Style vocabulary registry (structural, NOT rendering)
    STYLE_VOCABULARY: dict[str, dict[str, list[str]]] = {
        "scandinavian": {
            "materials": ["light oak", "pine wood", "natural linen", "wool knits"],
            "lighting": ["bright natural daylight", "soft diffused sun rays"],
            "furniture": ["minimal furniture", "functional storage", "clean lines"],
            "atmosphere": ["cozy", "airy", "warm", "hygge"],
            "architecture": ["open plan", "minimal ornamentation"],
        },
        "japandi": {
            "materials": ["oak", "bamboo", "washi paper", "linen", "matte ceramics"],
            "lighting": ["soft natural daylight", "warm ambient lighting"],
            "furniture": ["low profile furniture", "minimal forms", "built-in storage"],
            "atmosphere": ["calm", "balanced", "zen", "wabi-sabi"],
            "architecture": ["clean geometry", "natural materials", "minimal shadow lines"],
        },
        "luxury": {
            "materials": ["calacatta marble", "polished brass", "rich velvet", "dark walnut", "silk"],
            "lighting": ["warm golden glow", "dramatic accent lighting", "sparkling reflection highlights"],
            "furniture": ["premium designer furniture", "statement pieces", "upholstered headboard"],
            "atmosphere": ["elegant", "exclusive", "high end", "grandiose"],
            "architecture": ["elegant symmetry", "grandiose proportions", "rich layered composition"],
        },
        "loft": {
            "materials": ["exposed brick", "raw concrete", "structural steel", "reclaimed wood", "distressed leather"],
            "lighting": ["moody industrial lighting", "warm Edison bulbs", "large factory window daylight"],
            "furniture": ["industrial furniture", "salvaged pieces", "open shelving"],
            "atmosphere": ["urban", "raw", "authentic", "industrial"],
            "architecture": ["open loft floor plan", "high ceilings", "raw architectural elements"],
        },
        "industrial": {
            "materials": ["raw metal", "aged wood", "concrete", "patinated steel"],
            "lighting": ["industrial pendants", "track lighting", "exposed bulb fixtures"],
            "furniture": ["factory inspired furniture", "metal frames", "workbench surfaces"],
            "atmosphere": ["urban", "gritty", "unrefined", "functional"],
            "architecture": ["exposed systems", "structural honesty", "utilitarian layout"],
        },
        "minimal": {
            "materials": ["matte surfaces", "oak", "stone", "lacquered finishes"],
            "lighting": ["soft diffuse light", "hidden LED strips", "natural daylight"],
            "furniture": ["minimal furniture", "floating elements", "built-in storage"],
            "atmosphere": ["clean", "quiet", "uncluttered", "serene"],
            "architecture": ["clean geometry", "strong lines", "extreme simplicity", "spaciousness"],
        },
        "modern": {
            "materials": ["light wood", "glass", "metal", "concrete"],
            "lighting": ["natural daylight", "recessed LED", "ambient glow"],
            "furniture": ["clean-lined furniture", "modular pieces", "functional design"],
            "atmosphere": ["contemporary", "sleek", "uncluttered", "balanced"],
            "architecture": ["clean lines", "open plan", "geometric forms"],
        },
        "warm_modern": {
            "materials": ["warm wood", "textured fabrics", "natural stone"],
            "lighting": ["warm ambient lighting", "soft shadows", "natural daylight"],
            "furniture": ["comfortable modern furniture", "organic shapes", "layered textures"],
            "atmosphere": ["inviting", "warm", "relaxed", "cohesive"],
            "architecture": ["soft lines", "layered spaces", "harmonic proportions"],
        },
    }

    ROOM_VOCABULARY: dict[str, dict[str, list[str]]] = {
        "bedroom": {
            "furniture": ["upholstered bed", "bedside tables", "premium textiles", "wardrobe"],
            "atmosphere": ["restful", "private", "calm"],
            "architecture": ["soft lighting", "accent wall"],
        },
        "living_room": {
            "furniture": ["modular sofa", "coffee table", "media console", "media unit"],
            "atmosphere": ["social", "relaxed", "inviting"],
            "architecture": ["open plan", "feature wall"],
        },
        "kitchen": {
            "furniture": ["cabinetry", "island", "dining area", "breakfast bar"],
            "atmosphere": ["functional", "bright", "clean"],
            "architecture": ["work triangle", "linear layout"],
        },
        "bathroom": {
            "furniture": ["vanity", "shower", "stone finishes", "freestanding tub"],
            "atmosphere": ["spa-like", "clean", "serene"],
            "architecture": ["wet zone separation", "natural light"],
        },
        "office": {
            "furniture": ["workstation", "shelving", "task lighting", "ergonomic chair"],
            "atmosphere": ["focused", "organized", "inspired"],
            "architecture": ["dedicated workspace", "storage integration"],
        },
        "apartment": {
            "furniture": ["flexible furniture", "multi-functional pieces", "storage solutions"],
            "atmosphere": ["urban", "efficient", "modern"],
            "architecture": ["open plan", "high ceilings", "large windows"],
        },
    }

    INTENT_ALIASES: dict[str, str] = {
        "make it": "full_redesign",
        "transform": "full_redesign",
        "redesign": "full_redesign",
        "replace": "replace_object",
        "swap": "replace_object",
        "remove": "remove_object",
        "delete": "remove_object",
        "add": "add_decor",
        "put": "add_decor",
        "place": "add_decor",
        "recolor": "recolor_object",
        "repaint": "recolor_object",
        "change color": "recolor_object",
    }

    STYLE_ALIASES: dict[str, str] = {
        "scandinavian": "scandinavian",
        "scandi": "scandinavian",
        "nordic": "scandinavian",
        "japandi": "japandi",
        "japanese": "japandi",
        "luxury": "luxury",
        "luxurious": "luxury",
        "premium": "luxury",
        "loft": "loft",
        "industrial": "loft",
        "industrial style": "loft",
        "minimal": "minimal",
        "minimalist": "minimal",
        "modern": "modern",
        "contemporary": "modern",
        "warm modern": "warm_modern",
        "warm_modern": "warm_modern",
    }

    @classmethod
    def expand(cls, expansion_input: ExpansionInput) -> DesignBrief:
        """
        Main entry point.
        Returns structured DesignBrief from raw inputs.
        Optionally enriches with DesignIntentProfile from DesignLLMBrain.
        """
        raw = expansion_input.raw_user_prompt.strip()
        intent = cls._normalize_intent(raw, expansion_input.intent)
        style = cls._infer_style(raw, expansion_input.detected_style)
        room = cls._normalize_room(raw, expansion_input.detected_room_type)

        vocab = cls.STYLE_VOCABULARY.get(style, cls.STYLE_VOCABULARY["warm_modern"])
        room_vocab = cls.ROOM_VOCABULARY.get(room, cls.ROOM_VOCABULARY["living_room"])

        brief = DesignBrief(
            normalized_intent=intent,
            inferred_style=style,
            room_type=room,
            materials_primary=list(vocab.get("materials", [])),
            lighting_primary=vocab.get("lighting", []),
            atmosphere_supporting=vocab.get("atmosphere", []),
            architectural_elements=vocab.get("architecture", []) + room_vocab.get("architecture", []),
            composition_rules=["balanced composition", "natural focal points"],
            missing_information_filled=cls._detect_missing_info(raw, style, room),
            semantic_confidence_scores={
                "style_confidence": cls._style_confidence(raw, style),
                "room_confidence": cls._room_confidence(raw, room),
            },
        )

        # Merge hierarchical data from DesignIntentProfile if available
        if expansion_input.design_intent_profile:
            dip = expansion_input.design_intent_profile
            hierarchical = getattr(dip, 'hierarchical_data', {})
            
            if hierarchical:
                # Override with hierarchical data if present
                if hierarchical.get("core_identity"):
                    brief.core_identity.extend(hierarchical["core_identity"])
                if hierarchical.get("secondary_identity"):
                    brief.secondary_identity.extend(hierarchical["secondary_identity"])
                if hierarchical.get("materials_primary"):
                    brief.materials_primary.extend(hierarchical["materials_primary"])
                elif dip.materials:
                    brief.materials_primary.extend(dip.materials)
                if hierarchical.get("lighting_primary"):
                    brief.lighting_primary.extend(hierarchical["lighting_primary"])
                elif dip.lighting:
                    brief.lighting_primary.extend(dip.lighting)
                if hierarchical.get("atmosphere_core"):
                    brief.atmosphere_core.extend(hierarchical["atmosphere_core"])
                if hierarchical.get("atmosphere_supporting"):
                    brief.atmosphere_supporting.extend(hierarchical["atmosphere_supporting"])
                if dip.atmosphere:
                    brief.atmosphere_supporting.extend(dip.atmosphere)
                if hierarchical.get("architectural_elements"):
                    brief.architectural_elements.extend(hierarchical["architectural_elements"])
                if dip.architectural_language:
                    brief.architectural_elements.extend(dip.architectural_language)

            brief.hierarchy_data = dict(hierarchical) if hierarchical else {}
            raw_dominance = getattr(dip, "dominance_map", {}) or {}
            brief.dominance_map = dict(raw_dominance)

        return brief

    @classmethod
    def _normalize_intent(cls, raw_prompt: str, explicit_intent: str | None) -> str:
        if explicit_intent:
            return explicit_intent.lower().strip()
        lower = raw_prompt.lower()
        for alias, canonical in cls.INTENT_ALIASES.items():
            if alias in lower:
                return canonical
        return "full_redesign"

    @classmethod
    def _infer_style(cls, raw_prompt: str, explicit_style: str | None) -> str:
        if explicit_style:
            normalized = explicit_style.lower().strip().replace(" ", "_")
            return cls.STYLE_ALIASES.get(normalized, normalized)
        lower = raw_prompt.lower()
        for alias, canonical in cls.STYLE_ALIASES.items():
            if alias in lower:
                return canonical
        return "warm_modern"

    @classmethod
    def _normalize_room(cls, raw_prompt: str, explicit_room: str | None) -> str:
        if explicit_room:
            normalized = explicit_room.lower().strip().replace(" ", "_")
            return normalized
        lower = raw_prompt.lower()
        for room_key in cls.ROOM_VOCABULARY:
            if room_key in lower or room_key.replace("_", " ") in lower:
                return room_key
        return "living_room"

    @classmethod
    def _detect_missing_info(cls, raw_prompt: str, style: str, room: str) -> bool:
        missing = []
        if style == "warm_modern":
            missing.append("style")
        if room == "living_room" and "living" not in raw_prompt.lower():
            missing.append("room")
        return len(missing) > 0

    @classmethod
    def _style_confidence(cls, raw_prompt: str, inferred_style: str) -> float:
        lower = raw_prompt.lower()
        alias = inferred_style.replace("_", " ")
        if alias in lower or inferred_style in lower:
            return 1.0
        if inferred_style in cls.STYLE_ALIASES:
            return 0.8
        return 0.3

    @classmethod
    def _room_confidence(cls, raw_prompt: str, inferred_room: str) -> float:
        lower = raw_prompt.lower()
        if inferred_room in lower or inferred_room.replace("_", " ") in lower:
            return 1.0
        return 0.4
