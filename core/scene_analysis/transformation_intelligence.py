import json
import re
from typing import Any, Optional
from pydantic import BaseModel, Field

from core.logging.logger import get_logger
from core.scene_analysis.scene_graph import SceneGraphBuilder

logger = get_logger()

# Вспомогательный словарь ключевых слов для резервного (Degraded) режима
FALLBACK_KEYWORDS = {
    "replace_object": ["замени", "поменяй", "обнови", "поставь", "replace", "change", "substitute"],
    "remove_object": ["удали", "убери", "сотри", "очисти", "удаление", "без", "remove", "delete", "erase"],
    "recolor_object": ["перекрась", "цвет", "покрась", "recolor", "color", "paint"],
    "improve_lighting": ["свет", "освещение", "светлее", "темнее", "light", "lighting", "bright"],
    "add_decor": ["растения", "цветы", "декор", "ковер", "шторы", "картина", "добавь", "plant", "rug", "decor"],
    "change_style": ["стиль", "дизайн", "осовремень", "style", "design", "restyle"],
    "full_redesign": ["полный", "капитальный", "полностью", "все", "всю", "комната", "full", "complete", "redesign"]
}


class ConstraintsSchema(BaseModel):
    preserve_windows: bool = Field(default=True)
    preserve_doors: bool = Field(default=True)
    preserve_layout: bool = Field(default=True)
    preserve_plumbing: bool = Field(default=True)


class IntentActionSchema(BaseModel):
    action: str = Field(description="One of: full_redesign, replace_object, remove_object, recolor_object, change_style, improve_lighting, add_decor")
    targets: list[str] = Field(default_factory=list, description="Targets of the modification (e.g. ['sofa'], ['wall'])")
    scope: str = Field(description="global or local")
    preserve_geometry: bool = Field(default=True)
    transformation_intensity: str = Field(default="medium")


class LLMIntentSchema(BaseModel):
    scene_type: str = Field(default="interior", description="interior or exterior")
    space_category: str = Field(default="residential", description="residential or commercial")
    room_type: str = Field(default="living_room", description="living_room, bedroom, kitchen, bathroom, office, cafe, restaurant, hotel, lobby, facade, other")
    actions: list[IntentActionSchema] = Field(default_factory=list, description="List of actions to perform")
    style: Optional[str] = Field(default=None, description="Requested style name or null")
    materials: list[str] = Field(default_factory=list, description="Requested materials")
    lighting: Optional[str] = Field(default=None, description="Lighting profile description or null")
    constraints: ConstraintsSchema = Field(default_factory=ConstraintsSchema)


class TransformationIntelligence:
    def __init__(self):
        self.graph_builder = SceneGraphBuilder()

    def _get_llm(self) -> Any:
        from core.providers.registry import ProviderRegistry, ProviderType
        registry = ProviderRegistry.get_instance()
        # PRODUCTION: Gemini (via OpenRouter or native) is the primary "Architecture Brain"
        for provider_name in ("gemini", "fallback", "openrouter", "ollama"):
            try:
                return registry.get(ProviderType.LLM, provider_name)
            except (ValueError, KeyError):
                continue
            except Exception as e:
                logger.debug(f"Failed to get LLM provider '{provider_name}': {e}")
        return None

    async def _parse_intent_with_llm(
        self,
        prompt: str,
        selected_object_label: str | None = None,
        style_preset: str | None = None,
        trace_id: str | None = None
    ) -> dict[str, Any] | None:
        """
        Calls the lightweight LLM to parse the intent into a structured schema with Pydantic validation.
        """
        import time
        import traceback
        llm = self._get_llm()
        if not llm:
            logger.warning(f"[TRACE: {trace_id or 'N/A'}] No LLM provider found for intent parsing.")
            return None

        system_prompt = (
            "You are a world-class architectural AI orchestration engine.\n\n"
            "Your task is to analyze:\n"
            "1. User request\n"
            "2. Scene type\n"
            "3. Selected object\n"
            "4. Current style\n"
            "5. Room classification\n\n"
            "You must convert the request into STRICT STRUCTURED JSON.\n\n"
            "CRITICAL REQUIREMENTS:\n"
            "- NEVER hallucinate objects not present in request.\n"
            "- NEVER modify structural geometry unless explicitly requested.\n"
            "- ALWAYS preserve windows, doors, exterior views, plumbing, and architectural boundaries unless user explicitly requests reconstruction.\n"
            "- ALWAYS separate global and local actions.\n"
            "- ALWAYS extract multiple actions independently.\n"
            "- ALWAYS classify request intensity carefully.\n"
            "- ALWAYS prioritize user text over menu preset.\n"
            "- ALWAYS detect preservation constraints from negations:\n"
            "  examples:\n"
            "  - \"don't touch walls\"\n"
            "  - \"keep windows\"\n"
            "  - \"leave ceiling\"\n"
            "  - \"preserve layout\"\n\n"
            "SCENE RULES:\n"
            "- Bathrooms and kitchens MUST default to preserve_geometry=true.\n"
            "- Exterior scenes MUST default to preserve_geometry=true.\n"
            "- Cozy / aesthetic / warm / inviting requests:\n"
            "  -> action=change_style\n"
            "  -> scope=global\n"
            "  -> intensity=medium\n"
            "  -> preserve_geometry=true\n\n"
            "OUTPUT STRICT JSON ONLY.\n\n"
            "Schema:\n"
            "{\n"
            "  \"scene_type\": \"interior|exterior\",\n"
            "  \"space_category\": \"residential|commercial\",\n"
            "  \"room_type\": \"living_room|bedroom|kitchen|bathroom|office|cafe|restaurant|hotel|lobby|facade|other\",\n"
            "  \"actions\": [\n"
            "    {\n"
            "      \"action\": \"full_redesign|replace_object|remove_object|recolor_object|change_style|improve_lighting|add_decor\",\n"
            "      \"targets\": [],\n"
            "      \"scope\": \"global|local\",\n"
            "      \"preserve_geometry\": true,\n"
            "      \"transformation_intensity\": \"low|medium|high\"\n"
            "    }\n"
            "  ],\n"
            "  \"style\": null,\n"
            "  \"materials\": [],\n"
            "  \"lighting\": null,\n"
            "  \"constraints\": {\n"
            "    \"preserve_windows\": true,\n"
            "    \"preserve_doors\": true,\n"
            "    \"preserve_layout\": true,\n"
            "    \"preserve_plumbing\": true\n"
            "  }\n"
            "}"
        )

        user_input = (
            f"User Prompt: '{prompt}'\n"
            f"Selected Object: '{selected_object_label or 'None'}'\n"
            f"Menu Style: '{style_preset or 'None'}'"
        )

        provider_name = "Unknown"
        try:
            info = await llm.get_model_info()
            provider_name = f"{info.get('provider', 'unknown')}:{info.get('model', 'unknown')}"
        except Exception:
            pass

        start_time = time.time()
        try:
            logger.info(f"[TRACE: {trace_id or 'N/A'}] Transformation Intelligence: Requesting structured LLM intent parse from {provider_name}...")
            raw_response = await llm.generate_text(user_input, system_prompt=system_prompt)
            latency = time.time() - start_time

            # Strip potential markdown code blocks
            cleaned_resp = raw_response.strip()
            if cleaned_resp.startswith("```"):
                cleaned_resp = re.sub(r"^```(?:json)?\n|```$", "", cleaned_resp, flags=re.MULTILINE).strip()

            data = json.loads(cleaned_resp)

            # Pydantic JSON schema validation
            validated = LLMIntentSchema(**data)
            logger.info(f"[TRACE: {trace_id or 'N/A'}] Transformation Intelligence: LLM parsing validated successfully in {latency:.3f}s: {validated.model_dump()}")
            return validated.model_dump()
        except Exception as e:
            latency = time.time() - start_time
            tb = traceback.format_exc()
            logger.error(
                f"[TRACE: {trace_id or 'N/A'}] LLM Intent parsing/validation failed.\n"
                f"Provider: {provider_name}\n"
                f"Latency: {latency:.3f}s\n"
                f"Exception: {e}\n"
                f"Traceback:\n{tb}"
            )
            return None

    def _run_degraded_fallback(
        self,
        prompt_text: str,
        selected_object_label: str | None = None,
        style_preset: str | None = None
    ) -> dict[str, Any]:
        """
        Degraded static fallback engine when LLM is unavailable or crashes.
        Supports multi-intent parsing, negation detection, intensity parsing,
        and prevents 'make cozy' from triggering full redesign.
        """
        logger.info("Transformation Intelligence: Executing Enhanced Degraded Mode static rules...")

        # 1. Parse negations and preserve geometry requests
        negation_patterns = [
            r"(?:don't|do not|keep|preserve|without|avoid|not touch|no)\s+(\w+)",
            r"(?:не|без|сохрани|оставь|не трогай)\s+(\w+)"
        ]
        negated_targets = set()
        for pattern in negation_patterns:
            matches = re.findall(pattern, prompt_text)
            for m in matches:
                negated_targets.add(m.lower())

        preserve_geom = False
        if any(w in prompt_text for w in ["keep", "preserve", "сохрани", "оставь", "не трогай", "don't touch", "do not touch"]):
            preserve_geom = True

        # 2. Parse intensity
        intensity = "medium"
        low_indicators = ["low", "light", "slight", "soft", "немного", "слегка", "чуть", "минимально"]
        high_indicators = ["high", "full", "complete", "major", "сильно", "полностью", "капитально", "абсолютно"]
        if any(w in prompt_text for w in low_indicators):
            intensity = "low"
        elif any(w in prompt_text for w in high_indicators):
            intensity = "high"

        # 3. Detect actions
        detected_actions = []

        # "Make cozy" detection -> prevent full redesign, force change_style
        is_cozy = any(w in prompt_text for w in ["cozy", "уют", "aesthetic", "красиво", "симпатично"])

        if is_cozy:
            detected_actions.append({
                "action": "change_style",
                "targets": [],
                "scope": "global"
            })
            preserve_geom = True
        else:
            # Map keyword detection
            for act_name, keywords in FALLBACK_KEYWORDS.items():
                # Avoid full redesign if it's not explicitly requested or we have local targets
                if act_name == "full_redesign" and not any(w in prompt_text for w in ["полный", "капитальный", "full", "complete", "redesign"]):
                    continue
                for kw in keywords:
                    if kw in prompt_text:
                        # Guess targets from prompt (nouns near actions)
                        targets = []
                        if selected_object_label:
                            targets.append(selected_object_label)
                        else:
                            # Try to extract potential target words
                            potential_targets = ["sofa", "couch", "bed", "chair", "table", "wall", "walls", "floor", "ceiling", "window", "door", "plants", "plant", "decor"]
                            for pt in potential_targets:
                                if pt in prompt_text and pt not in negated_targets:
                                    targets.append(pt)

                        scope = "local" if (selected_object_label or targets) and act_name in ("replace_object", "remove_object", "recolor_object") else "global"

                        detected_actions.append({
                            "action": act_name,
                            "targets": list(set(targets)),
                            "scope": scope
                        })
                        break

        # Fallback to a single action if nothing detected
        if not detected_actions:
            act = "replace_object" if selected_object_label else "full_redesign"
            scope = "local" if selected_object_label else "global"
            detected_actions.append({
                "action": act,
                "targets": [selected_object_label] if selected_object_label else [],
                "scope": scope
            })

        # Check for structural targets in actions or prompt text to enforce preserve_geometry
        structural_keywords = ["wall", "walls", "floor", "ceiling", "window", "door", "стены", "пол", "потолок", "окно", "дверь"]
        if any(sk in prompt_text for sk in structural_keywords) or preserve_geom:
            preserve_geom = True

        # Determine localized flag
        localized = any(a["scope"] == "local" for a in detected_actions)

        return {
            "actions": detected_actions,
            "style": style_preset,
            "materials": [],
            "lighting": None,
            "preserve_geometry": preserve_geom,
            "transformation_intensity": intensity,
            "localized": localized,
            "degraded_mode": True
        }

    def _parse_intent_deterministically(
        self,
        prompt_text: str,
        selected_object_label: str | None = None,
        style_preset: str | None = None
    ) -> dict | None:
        """
        Локальный детерминированный парсер намерений.
        Пытается распарсить MVP сценарии. Если сценарий не MVP или не распознан, возвращает None.
        """
        prompt_lower = prompt_text.lower().strip()

        # Список ключевых слов для MVP сценариев
        mvp_keywords = []
        for keywords in FALLBACK_KEYWORDS.values():
            mvp_keywords.extend(keywords)

        # Добавим названия стилей и комнат в список MVP признаков
        style_indicators = ["scandinavian", "скандинав", "сканди", "japandi", "джапанди", "minimal", "минимал", "luxury", "люкс", "премиум", "premium", "loft", "лофт", "industrial", "индустри", "modern", "contemporary"]
        room_indicators = ["living", "hall", "гостиная", "зал", "bedroom", "спальня", "kitchen", "кухня", "bathroom", "ванная", "санузел", "office", "кабинет", "hotel", "room", "facade", "фасад", "exterior"]

        is_mvp = (
            selected_object_label is not None
            or any(kw in prompt_lower for kw in mvp_keywords)
            or any(sw in prompt_lower for sw in style_indicators)
            or any(rw in prompt_lower for rw in room_indicators)
            or not prompt_lower  # Пустой промпт тоже MVP (дефолтный редизайн)
        )

        if not is_mvp:
            return None

        # 1. Определение стиля (style)
        style = style_preset
        style_keywords = {
            "scandinavian": ["scandinavian", "скандинав", "сканди"],
            "japandi": ["japandi", "джапанди"],
            "minimal": ["minimalist", "minimalism", "minimal", "минимализм"],
            "luxury": ["luxury", "люкс", "премиум", "premium", "expensive"],
            "loft": ["loft", "лофт", "industrial", "индустриальный"],
            "warm_modern": ["warm modern", "теплый модерн"],
            "dark_modern": ["dark modern", "темный модерн", "брутал"],
            "cozy_natural": ["cozy natural", "эко", "природный"],
            "hotel_style": ["hotel style", "отель", "гостиница"]
        }
        if not style:
            for style_key, kws in style_keywords.items():
                if any(kw in prompt_lower for kw in kws):
                    style = style_key
                    break
        if not style:
            style = "warm_modern"

        # 2. Определение типа комнаты (room_type)
        room_type = "living_room"
        room_keywords = {
            "living_room": ["living", "hall", "гостиная", "зал"],
            "bedroom": ["bedroom", "спальня"],
            "kitchen": ["kitchen", "кухня"],
            "bathroom": ["bathroom", "ванная", "санузел"],
            "office": ["office", "кабинет"],
            "cafe": ["cafe", "кафе"],
            "restaurant": ["restaurant", "ресторан"],
            "hotel": ["hotel", "отель", "гостиница", "номер"],
            "lobby": ["lobby", "лобби"],
            "facade": ["facade", "фасад", "exterior", "экстерьер"]
        }
        for room_key, kws in room_keywords.items():
            if any(kw in prompt_lower for kw in kws):
                room_type = room_key
                break

        # 3. Определение действия (intent / action)
        remove_keywords = ["remove", "delete", "erase", "удали", "убери", "сотри", "очисти", "удаление", "без"]
        recolor_keywords = ["recolor", "color", "paint", "make", "перекрась", "цвет", "покрась", "сделай"]
        replace_keywords = ["replace", "change", "substitute", "замени", "поменяй", "обнови"]
        add_keywords = ["add", "put", "добавь", "поставь", "вставь"]

        intent = "full_redesign"
        scope = "global"
        target = selected_object_label

        potential_targets = ["sofa", "couch", "bed", "chair", "table", "wall", "walls", "floor", "ceiling", "window", "door", "plant", "plants", "decor", "lamp", "light"]
        detected_targets = []
        if selected_object_label:
            detected_targets.append(selected_object_label)
        else:
            for pt in potential_targets:
                if pt in prompt_lower:
                    detected_targets.append(pt)

        if detected_targets:
            scope = "local"
            if any(kw in prompt_lower for kw in remove_keywords):
                intent = "remove_object"
            elif any(kw in prompt_lower for kw in recolor_keywords):
                intent = "recolor_object"
            else:
                intent = "replace_object"
            target = detected_targets[0]
        else:
            intent = "full_redesign"
            scope = "global"

        # 4. Определение preserve_geometry и strength
        preserve_geometry = False
        if scope == "local":
            if intent == "recolor_object":
                preserve_geometry = True
                strength = 0.65
            elif intent == "remove_object":
                preserve_geometry = False
                strength = 1.0
            else: # replace_object / add
                preserve_geometry = False
                strength = 0.95
        else:
            intent = "full_redesign"
            preserve_geometry = False
            strength = 0.90

        if room_type in ("kitchen", "bathroom"):
            preserve_geometry = True

        return {
            "intent": intent,
            "style": style,
            "room_type": room_type,
            "target": target,
            "scope": scope,
            "preserve_geometry": preserve_geometry,
            "strength": strength,
            "degraded_mode": False,
            "confidence_score": 1.0
        }

    async def analyze(
        self,
        image_path: str,
        user_prompt: str | None = None,
        intent: str | None = None,
        selected_object_label: str | None = None,
        style_preset: str | None = None,
        trace_id: str | None = None,
        parent_version_id: Any | None = None
    ) -> dict[str, Any]:
        """
        Transformation Intelligence Layer:
        Analyzes the source image, YOLO detections, and user prompt.
        Calculates scores and routes to the best model settings.
        """
        logger.info("Transformation Intelligence Layer: Starting analysis...")
        prompt_text = (user_prompt or "").lower().strip()

        # 1. Build Scene Graph
        graph = await self.graph_builder.build(image_path, parent_version_id=parent_version_id)

        # 2. Scene completeness score
        interior_objects = [
            obj for obj in graph.objects
            if obj.label.lower() in ("sofa", "couch", "bed", "chair", "dining table", "table", "tv", "refrigerator", "bench")
        ]

        if not interior_objects:
            scene_completeness_score = 0.15
        elif len(interior_objects) == 1:
            scene_completeness_score = 0.35
        elif len(interior_objects) <= 3:
            scene_completeness_score = 0.60
        else:
            scene_completeness_score = 0.85

        clutter_level = min(1.0, len(graph.objects) / 12.0)

        # 3. Intent parsing (deterministic first, fallback to LLM for experimental requests)
        parsed_mvp = self._parse_intent_deterministically(prompt_text, selected_object_label, style_preset)

        degraded = False
        if parsed_mvp:
            action = parsed_mvp["intent"]
            style = parsed_mvp["style"]
            room_type = parsed_mvp["room_type"]
            target = parsed_mvp["target"]
            scope = parsed_mvp["scope"]
            preserve_geometry = parsed_mvp["preserve_geometry"]
            strength = parsed_mvp["strength"]
            degraded = parsed_mvp["degraded_mode"]
            confidence_score = parsed_mvp["confidence_score"]
            intensity_str = "high" if action == "full_redesign" else "medium"

            actions = [{
                "action": action,
                "targets": [target] if target else [],
                "scope": scope,
                "preserve_geometry": preserve_geometry,
                "transformation_intensity": intensity_str
            }]
            graph.room_type = room_type
        else:
            # Нераспознанный запрос: пробуем LLM с последующим degraded-fallback
            llm_data = await self._parse_intent_with_llm(prompt_text, selected_object_label, style_preset, trace_id=trace_id)
            if llm_data:
                actions = llm_data.get("actions", [])
                constraints = llm_data.get("constraints", {})
                preserve_geometry = constraints.get("preserve_layout", True) if isinstance(constraints, dict) else getattr(constraints, "preserve_layout", True)

                if actions:
                    intensity_str = actions[0].get("transformation_intensity", "medium") if isinstance(actions[0], dict) else getattr(actions[0], "transformation_intensity", "medium")
                    preserve_geometry = preserve_geometry or any(
                        (a.get("preserve_geometry", True) if isinstance(a, dict) else getattr(a, "preserve_geometry", True))
                        for a in actions
                    )
                else:
                    intensity_str = "medium"
                confidence_score = 0.95
            else:
                degraded = True
                fallback_data = self._run_degraded_fallback(prompt_text, selected_object_label, style_preset)
                actions = fallback_data["actions"]
                preserve_geometry = fallback_data["preserve_geometry"]
                intensity_str = fallback_data["transformation_intensity"]
                has_keywords = any(any(kw in prompt_text for kw in keywords) for keywords in FALLBACK_KEYWORDS.values())
                confidence_score = 0.65 if has_keywords else 0.35

        # Force preserve_geometry if CLIP/DINOv2 classifier returned conservative_mode due to low confidence
        if getattr(graph, "conservative_mode", False):
            preserve_geometry = True
            logger.info("Conservative mode active (low confidence scene analysis). Forcing geometry preservation.")

        # Determine primary action and scope for backward compatibility
        action_priority = {
            "full_redesign": 1,
            "replace_object": 2,
            "remove_object": 3,
            "recolor_object": 4,
            "change_style": 5,
            "add_decor": 6,
            "improve_lighting": 7
        }
        sorted_actions = sorted(
            actions,
            key=lambda a: action_priority.get(a.get("action", "full_redesign"), 99)
        )
        action = sorted_actions[0].get("action", "full_redesign") if sorted_actions else "full_redesign"
        scope = sorted_actions[0].get("scope", "global") if sorted_actions else "global"

        # Override with explicit frontend intent if provided
        if intent:
            action = intent

        # 4. Calculate redesign intensity score
        if intensity_str == "low":
            redesign_intensity_score = 0.35
        elif intensity_str == "high":
            redesign_intensity_score = 0.85
        else:
            redesign_intensity_score = 0.65

        finish_score = graph.metadata.get("finish_score", 1.0)
        finish_state = graph.metadata.get("finish_state", "empty_finished_room")

        # Empty rooms require high intensity to generate objects from scratch
        # BUT if it is a finished renovated room, we MUST preserve geometry/walls and set balanced intensity
        if scene_completeness_score < 0.40 and action == "full_redesign":
            if finish_state == "empty_finished_room":
                redesign_intensity_score = 0.65
                preserve_geometry = True
                logger.info("Empty room with finished renovation detected. Preserving geometry & setting balanced intensity.")
            else:
                redesign_intensity_score = 0.90
                preserve_geometry = False  # Let model structure walls freely
                logger.info("Empty raw/unfinished room detected. Disabling geometry preservation & setting high intensity.")

        # SCENE CLASSIFIER INFLUENCE ON GEOMETRY & ROUTING
        if graph.scene_type == "exterior":
            if action != "full_redesign" or redesign_intensity_score < 0.80:
                preserve_geometry = True
                logger.info("Exterior scene detected. Forcing geometry preservation to protect building outline.")
        elif graph.room_type in ("kitchen", "bathroom"):
            preserve_geometry = True
            logger.info(f"Fixed-layout room ({graph.room_type}) detected. Forcing geometry preservation.")

        # 5. Geometry preservation score mapping
        geometry_preservation_score = 0.85
        if scope == "local":
            geometry_preservation_score = 0.95
        elif not preserve_geometry:
            geometry_preservation_score = 0.45

        # 6. Object isolation and aesthetic enhancement score
        object_isolation_confidence = 0.95 if selected_object_label else 0.0

        aesthetic_enhancement_score = 0.75
        is_luxury = style_preset == "luxury" or any(
            w in prompt_text for w in ["люкс", "премиум", "luxury", "premium", "expensive"]
        )
        if is_luxury:
            aesthetic_enhancement_score = 0.95

        # 7. Model category routing decisions & Strength Logic (Section 6)
        if action == "replace_object":
            strength = 0.95
            logger.info("Forcing replace_object strength to 0.95 to prevent melting furniture artifacts.")
        elif action == "remove_object":
            strength = 1.0
        elif action == "change_style":
            if intensity_str == "low":
                strength = 0.55
            elif intensity_str == "high":
                strength = 0.65
            else:
                strength = 0.60
        elif action == "full_redesign":
            if intensity_str == "low":
                strength = 0.80
            elif intensity_str == "high":
                strength = 0.90
            else:
                strength = 0.85
        else:
            strength = redesign_intensity_score

        # Exterior capping at max 0.72 unless explicit reconstruction requested
        if graph.scene_type == "exterior":
            has_reconstruct = any(w in prompt_text for w in ["reconstruct", "rebuild", "facade redesign", "разрушь", "перестрой"])
            if not has_reconstruct:
                strength = min(strength, 0.72)
                logger.info(f"Exterior scene detected. Capping strength at {strength:.2f} to protect building outline.")

        if scope == "local":
            pipeline_type = "inpaint"
            model_category = "inpaint"
        else:
            if preserve_geometry:
                pipeline_type = "controlnet_inpaint"
            else:
                pipeline_type = "img2img"

            is_cinematic = "cinematic" in prompt_text or style_preset == "cinematic" or "flux" in prompt_text
            if is_cinematic:
                model_category = "cinematic"
            elif is_luxury:
                model_category = "luxury"
            else:
                model_category = "standard"

            # Apply material-heavy overrides
            is_material_heavy = any(
                w in prompt_text for w in ["материал", "плитка", "мрамор", "дерево", "травертин", "material", "wood", "marble", "tile"]
            )
            if is_material_heavy:
                model_category = "material"

        steps = 24
        cfg = 6.0
        if redesign_intensity_score < 0.40:
            steps = 18
            cfg = 5.5
        elif redesign_intensity_score > 0.80:
            steps = 28
            cfg = 6.5

        logger.info(
            f"Transformation Intelligence Result (Degraded={degraded}):\n"
            f"  - Action/Intent: {action} (Scope: {scope})\n"
            f"  - Completeness: {scene_completeness_score:.2f}, Intensity: {redesign_intensity_score:.2f}\n"
            f"  - Preserve Geometry: {preserve_geometry} (Score: {geometry_preservation_score:.2f})\n"
            f"  - Selected Pipeline: {pipeline_type} via {model_category}\n"
            f"  - Calculated Strength: {strength:.2f}"
        )

        return {
            "scene_completeness_score": scene_completeness_score,
            "redesign_intensity_score": redesign_intensity_score,
            "geometry_preservation_score": geometry_preservation_score,
            "object_isolation_confidence": object_isolation_confidence,
            "aesthetic_enhancement_score": aesthetic_enhancement_score,
            "degraded_mode": degraded,
            "confidence_score": confidence_score,
            "actions": actions,
            "scene_graph": graph.model_dump(),
            "decision": {
                "intent": action,
                "pipeline_type": pipeline_type,
                "provider_name": model_category,
                "model_category": model_category,
                "strength": round(strength, 2),
                "preserve_geometry": preserve_geometry,
                "steps": steps,
                "cfg": cfg
            }
        }
