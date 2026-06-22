import re
from typing import Any
from core.logging.logger import get_logger
from core.router.presets import get_preset, StylePreset

logger = get_logger()

# Премиум-словарь для замены простых названий на качественные описания
PREMIUM_VOCABULARY = {
    "sofa": "curved modular sofa, premium bouclé upholstery",
    "couch": "curved modular sofa, premium bouclé upholstery",
    "chair": "minimalist designer accent chair, high-end fabric",
    "table": "travertine coffee table, warm textured stone top",
    "dining table": "honed travertine dining table, elegant modern base",
    "bed": "low-profile bed with custom linen headboard, premium textiles",
    "rug": "thick hand-woven wool rug, organic textured pattern",
    "window": "large window, soft floor-to-ceiling linen curtains",
    "plant": "statement potted plant, minimalist clay planter",
    "lamp": "minimalist architectural floor lamp, warm indirect glow",
    "lighting": "warm indirect ambient lighting, soft hidden LED strip profiles",
    "light": "warm indirect ambient lighting, soft hidden LED strip profiles",
    "walls": "matte limewash walls, subtle mineral texture",
    "wall": "matte limewash walls, subtle mineral texture",
    "floor": "oiled wide-plank oak flooring, natural wood grain",
    "ceiling": "matte gypsum finish ceiling, warm integrated spotlights",
}

STYLE_KEYWORDS_MAP = {
    "scandinavian": ["scandinavian", "скандинав", "сканди"],
    "japandi": ["japandi", "джапанди", "японд"],
    "minimal": ["minimal", "минимал", "просто"],
    "luxury": ["luxury", "люкс", "премиум", "богат", "отель"],
    "loft": ["loft", "лофт", "индустри"],
    "warm_modern": ["warm modern", "теплый модерн"],
    "dark_modern": ["dark modern", "темный модерн", "брутал"],
    "cozy_natural": ["cozy natural", "эко", "природ"],
    "hotel_style": ["hotel style", "отель", "гостиниц"],
}


class PromptComposer:
    BASE_NEGATIVE_PROMPT = (
        "blurry, grainy, noisy, distorted furniture, warped walls, duplicate objects, "
        "floating furniture, bad perspective, cluttered room, ugly decor, low quality, "
        "artifacts, oversaturated, cartoon, CGI, unrealistic materials"
    )

    LOCALIZED_NEGATIVE_PROMPT = (
        "blurry, grainy, low quality, cartoon, CGI, mismatched seams, distorted edges, "
        "floating elements, unrealistic lighting, dark borders"
    )

    @classmethod
    def build_negative_prompt(cls, custom_negative: str | None = None, localized: bool = False) -> str:
        """Return the centralized negative prompt, optionally merged with a custom negative prompt."""
        base = cls.LOCALIZED_NEGATIVE_PROMPT if localized else cls.BASE_NEGATIVE_PROMPT
        if not custom_negative:
            return base
        return f"{base}, {custom_negative}"

    @classmethod
    def resolve_style_intelligence(
        cls,
        style_preset_name: str | None,
        custom_prompt: str | None,
        detected_scene_style: str | None = None
    ) -> tuple[str, list[str], str]:
        """
        Applies style priority, mutual exclusion, and material consistency rules.
        Returns:
            resolved_style: The selected style string
            exclusions: List of strings/words to exclude to prevent style collisions
            style_materials: Consistent material block for this style
        """
        # 1. Style Priority System:
        # Priority: 1. explicit user text, 2. clicked preset, 3. detected scene, 4. fallback defaults
        prompt_lower = (custom_prompt or "").lower()
        explicit_style = None
        for name, kws in STYLE_KEYWORDS_MAP.items():
            if any(kw in prompt_lower for kw in kws):
                explicit_style = name
                break

        resolved = explicit_style or style_preset_name or detected_scene_style or "warm_modern"
        resolved = resolved.lower().strip()

        # Resolve aliases
        from core.design_reasoning.semantic_style_reasoner import STYLE_PRESETS_DATA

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

        resolved_key = style_aliases.get(resolved, resolved)
        if resolved_key not in STYLE_PRESETS_DATA:
            resolved_key = "warm_modern"

        preset = STYLE_PRESETS_DATA[resolved_key]
        exclusions = preset.get("forbidden_materials", [])
        materials_str = ", ".join(preset.get("materials", []))

        return resolved_key, exclusions, materials_str

    @classmethod
    def resolve_style_conflicts(cls, style_name: str | None, custom_prompt: str | None) -> str | None:
        """Kept for backward compatibility, routes to resolve_style_intelligence."""
        resolved, _, _ = cls.resolve_style_intelligence(style_name, custom_prompt)
        return resolved

    @classmethod
    def enhance_word(cls, word: str, style_name: str | None = None) -> str:
        """Replaces simple generic words with premium or style-specific design vocabulary equivalents."""
        if not word:
            return word
        word_cleaned = word.lower().strip()

        if style_name:
            from core.design_reasoning.semantic_style_reasoner import STYLE_PRESETS_DATA
            preset = STYLE_PRESETS_DATA.get(style_name)
            if preset:
                vocab = {}
                vocab.update(preset.get("furniture_vocabulary", {}))
                vocab.update(preset.get("decoration_vocabulary", {}))
                if word_cleaned in vocab:
                    return vocab[word_cleaned]

        return PREMIUM_VOCABULARY.get(word_cleaned, word)

    @classmethod
    def _format_hierarchy_layer(
        cls,
        design_hierarchy: dict[str, Any] | None,
        dominance_map: dict[str, Any] | None
    ) -> str:
        if not design_hierarchy:
            return ""

        buckets = [
            ("core identity", "core_identity"),
            ("secondary identity", "secondary_identity"),
            ("primary materials", "materials_primary"),
            ("secondary materials", "materials_secondary"),
            ("accent materials", "materials_accent"),
            ("primary lighting", "lighting_primary"),
            ("secondary lighting", "lighting_secondary"),
            ("core atmosphere", "atmosphere_core"),
            ("supporting atmosphere", "atmosphere_supporting"),
            ("architectural elements", "architectural_elements"),
            ("stylistic accents", "stylistic_accents"),
        ]

        weights = (dominance_map or {}).get("visual_dominance", {})
        layers = []
        for label, key in buckets:
            values = design_hierarchy.get(key, [])
            if not values:
                continue
            weight = weights.get(key)
            suffix = f" weight={weight:.2f}" if isinstance(weight, (int, float)) else ""
            layers.append(f"{label}{suffix}: {', '.join(str(value) for value in values)}")

        return f"design hierarchy — {' | '.join(layers)}" if layers else ""

    @classmethod
    def _format_dominance_layer(cls, dominance_map: dict[str, Any] | None) -> str:
        if not dominance_map:
            return ""

        segments = []
        dominant_material = dominance_map.get("dominant_material")
        if not dominant_material:
            material_weights = dominance_map.get("material_weights", {})
            if material_weights:
                dominant_material = max(material_weights.items(), key=lambda item: item[1])[0]
        if dominant_material:
            segments.append(f"dominant material system: {dominant_material}")

        dominant_lighting = dominance_map.get("dominant_lighting")
        if not dominant_lighting:
            lighting_weights = dominance_map.get("lighting_weights", {})
            if lighting_weights:
                dominant_lighting = max(lighting_weights.items(), key=lambda item: item[1])[0]
        if dominant_lighting:
            segments.append(f"dominant lighting system: {dominant_lighting}")

        conflicts = dominance_map.get("conflicts_resolved")
        if conflicts:
            segments.append(f"resolved conflicts: {'; '.join(conflicts)}")

        return f"visual dominance — {'; '.join(segments)}" if segments else ""

    @classmethod
    def compose(
        cls,
        intent: str,
        style_name: str | None = None,
        custom_prompt: str | None = None,
        room_type: str | None = None,
        object_type: str | None = None,
        reference_keywords: str | None = None,
        preserve_geometry: bool = True,
        premium_mode: bool = False,
        detected_scene_style: str | None = None,
        design_hierarchy: dict[str, Any] | None = None,
        dominance_map: dict[str, Any] | None = None,
        model_id: str | None = None,
        **kwargs: Any
    ) -> str:
        """
        Compose a multi-layer prompt following 8-layer architecture.
        Now includes model-specific optimization (FLUX vs SDXL).
        """
        # --- Model Awareness (Monetization Boost) ---
        is_flux = model_id and ("flux" in model_id.lower() or "schnell" in model_id.lower())
        quality_suffix = "high resolution, detailed"
        if is_flux:
            quality_suffix = "cinematic photo, architectural photography, highly detailed, raw style"
        # --------------------------------------------

        intent = (intent or "full_redesign").lower().strip()

        # Parse dropped and kept keywords from dominance conflicts to prevent leakage
        conflicts = (dominance_map or {}).get("conflicts_resolved", [])
        resolved_dropped_words = []
        kept_lighting = None
        for conf in conflicts:
            conf_lower = conf.lower()
            if "dropped conflicting" in conf_lower:
                match = re.search(r"dropped conflicting [^:]+:\s*([^,]+)", conf_lower)
                if match:
                    dropped_part = match.group(1)
                    resolved_dropped_words.extend([w.strip(" []'") for w in re.split(r"[,;]", dropped_part) if w.strip()])
            if "dropped conflicting lighting/mood" in conf_lower and "kept:" in conf_lower:
                match = re.search(r"kept:\s*(\w+)", conf_lower)
                if match:
                    kept_lighting = match.group(1)

        # Style resolution through intelligence resolver
        resolved_style, exclusions_list, style_materials = cls.resolve_style_intelligence(
            style_name, custom_prompt, detected_scene_style
        )

        preset = get_preset(resolved_style) if resolved_style else None

        # Clean user prompt from conflicting/excluded styles (Style Mutual Exclusion)
        cleaned_prompt = custom_prompt or ""
        if exclusions_list and custom_prompt:
            for word in exclusions_list:
                cleaned_prompt = re.sub(rf"\b{word}\w*\b", "", cleaned_prompt, flags=re.IGNORECASE)

        # Clean dropped words from user prompt to prevent leakage
        if resolved_dropped_words and cleaned_prompt:
            for word in resolved_dropped_words:
                cleaned_prompt = re.sub(rf"\b{word}\w*\b", "", cleaned_prompt, flags=re.IGNORECASE)
            cleaned_prompt = re.sub(r"\s+", " ", cleaned_prompt).strip()
            cleaned_prompt = re.sub(r",\s*,", ",", cleaned_prompt).strip(" ,")

        hierarchy_layer = cls._format_hierarchy_layer(design_hierarchy, dominance_map)
        dominance_layer = cls._format_dominance_layer(dominance_map)

        # 1. REMOVE_OBJECT_PIPELINE (No aesthetic noise or extra details)
        if intent == "remove_object":
            return "empty space, matching background, seamless inpainting, clean floor, clean wall, original lighting"

        # 2. SURFACE_EDIT_PIPELINE (For walls, floor, ceilings)
        is_surface = object_type in ("wall", "walls", "floor", "flooring", "ceiling")
        if is_surface and intent in ("recolor_object", "replace_object"):
            surface_enhanced = cls.enhance_word(object_type, resolved_style)
            if intent == "recolor_object":
                color_hint = f"colored in {resolved_style}" if (resolved_style and not preset) else "harmonious colors"
                intent_segment = f"{surface_enhanced} with {color_hint}, recolored surface"
            else:
                material_hint = f"materials like {preset.material_palette}" if preset else (style_materials or "new modern texture")
                intent_segment = f"modern {surface_enhanced}, {material_hint}, clean texture, seamless blend"

            layers = [
                intent_segment,
                f"{resolved_style} style" if resolved_style else "",
                hierarchy_layer,
                dominance_layer,
                "matching interior lighting, photorealistic finish"
            ]
            cleaned_layers = [layer.strip() for layer in layers if layer and layer.strip()]
            return ", ".join(cleaned_layers)

        # 3. LOCAL_EDIT_PIPELINE (For localized replacement/recoloring of specific furniture)
        is_localized = intent in ("replace_object", "recolor_object")
        if is_localized:
            obj = object_type or "object"
            obj_enhanced = cls.enhance_word(obj, resolved_style)

            if intent == "recolor_object":
                color_hint = f"colored in {resolved_style}" if (resolved_style and not preset) else "harmonious colors"
                intent_segment = f"{obj_enhanced} with {color_hint}, recolored surface"
            else:
                intent_segment = f"a beautiful modern {obj_enhanced}"
                if cleaned_prompt:
                    intent_segment = f"{intent_segment}, {cleaned_prompt.strip()}"

            material_hint = cls.enhance_word("materials", resolved_style)
            if preset:
                material_hint = f"matching {preset.material_palette}"
            elif style_materials:
                material_hint = style_materials

            layers = [
                intent_segment,
                f"{resolved_style} style" if resolved_style else "",
                hierarchy_layer,
                dominance_layer,
                material_hint,
                "seamless blend, natural lighting, perfect edges, photorealistic finish"
            ]
            cleaned_layers = [layer.strip() for layer in layers if layer and layer.strip()]
            return ", ".join(cleaned_layers)

        # 4. GLOBAL_REDESIGN_PIPELINE (For full room redesign or restyling)
        room = room_type or "room"
        if intent == "full_redesign":
            intent_segment = f"complete {room.replace('_', ' ')} redesign"
        elif intent == "change_style":
            intent_segment = f"restyled {room.replace('_', ' ')}"
        else:
            intent_segment = cleaned_prompt or "beautiful interior space"

        # Blend user prompt if it exists and this is not a local edit
        if cleaned_prompt:
            intent_segment = f"{intent_segment}, {cleaned_prompt.strip()}"

        style_segment = ""
        lighting_segment = "natural interior lighting"
        material_segment = style_materials if style_materials else "high quality materials"
        composition_segment = "balanced composition"
        object_constraints = ""
        preservation_segment = ""

        # Check if premium/luxury style is requested or explicitly in prompt
        is_luxury_style = resolved_style == "luxury" or style_name == "luxury"
        explicit_request = False
        if cleaned_prompt:
            prompt_lower = cleaned_prompt.lower()
            explicit_keywords = ["luxury", "premium", "8k", "photorealistic", "ultra", "architectural digest", "expensive", "люкс", "премиум"]
            if any(w in prompt_lower for w in explicit_keywords):
                explicit_request = True

        if premium_mode or is_luxury_style or explicit_request:
            quality_segment = "architectural digest photography, high-end apartment design, ultra-realistic textures, 8k resolution"
        else:
            quality_segment = ""

        if preset:
            style_segment = f"{preset.name} interior style"
            lighting_segment = preset.lighting_profile
            material_segment = f"finishes with {preset.material_palette}"
            composition_segment = preset.composition_hints

            # Clean dropped words from preset segments to prevent leakage
            if resolved_dropped_words:
                for word in resolved_dropped_words:
                    word_clean = word.lower().strip()
                    if word_clean in lighting_segment.lower():
                        if kept_lighting and any(x in kept_lighting for x in ["dark", "moody", "shadow"]):
                            lighting_segment = "moody low-key lighting, soft ambient shadows"
                        else:
                            lighting_segment = re.sub(rf"\b{word_clean}\w*\b", "", lighting_segment, flags=re.IGNORECASE)
                            lighting_segment = re.sub(r"\s+", " ", lighting_segment).strip(" ,")
                            if not lighting_segment:
                                lighting_segment = "natural interior lighting"
        elif resolved_style:
            style_segment = f"{resolved_style} interior style"



        # 6. Object Constraints Layer
        if room_type:
            object_constraints = f"maintain clean lines of the {room_type.replace('_', ' ')}"

        # 7. Preservation Layer
        if preserve_geometry:
            preservation_segment = "preserve room layout, maintain door and window positions, architectural structure"

        # Combine all 8 layers into a single clean list, filtering empty segments
        layers = [
            intent_segment,
            style_segment,
            hierarchy_layer,
            dominance_layer,
            material_segment,
            lighting_segment,
            composition_segment,
            object_constraints,
            preservation_segment,
            f"inspired by {reference_keywords}" if reference_keywords else "",
            quality_segment
        ]

        cleaned_layers = [layer.strip() for layer in layers if layer and layer.strip()]

        # --- SPONSORED LAYER INJECTION (VISUAL-ONLY ENFORCEMENT) ---
        # We do NOT inject specific product titles or brand names into the prompt
        # to prevent hallucinations. The actual product appearance is handled
        # via Visual Reference (ControlNet/IP-Adapter) in the Generation Pipeline.
        # We only add a generic category anchor to guide the AI where to focus.
        injected_products = kwargs.get("injected_products", [])
        if injected_products:
            descriptions = []
            for p in injected_products:
                # Use generic category name only, NO model names or brands.
                descriptions.append(f"high quality modern {p['category']}")

            if descriptions:
                cleaned_layers.insert(1, ", ".join(descriptions))
        # ----------------------------------------------------------

        return ", ".join(cleaned_layers)
