import json
import re
from typing import Any

import httpx

from core.logging.logger import get_logger
from core.providers.design_reasoner_provider import DesignReasonerProvider, DesignIntentProfile

logger = get_logger()

SYSTEM_PROMPT = (
    "You are an interior design intent analyst. "
    "Extract design intent from user input. "
    "Output ONLY valid JSON with these exact keys: "
    "room_type (string), style_hint (string), lifestyle (array), emotion (array), "
    "hospitality_inspiration (array), luxury_level (string: low/medium/high), "
    "materials (array), atmosphere (array), design_goal (string), "
    "confidence (object with lifestyle, emotion, materials, hospitality floats 0-1). "
    "No markdown. No explanations. No extra keys. JSON only."
)

OUTPUT_SCHEMA = ('{"room_type":"","style_hint":"","lifestyle":[],"emotion":[],'
                 '"hospitality_inspiration":[],"luxury_level":"medium","materials":[],'
                 '"atmosphere":[],"design_goal":"","confidence":{"lifestyle":0.5,"emotion":0.5,"materials":0.5,"hospitality":0.5}}')


class OllamaDesignReasoner(DesignReasonerProvider):
    PRIMARY_MODEL = "qwen3.5:9b"
    FALLBACK_MODEL = "llama3.1:8b-instruct-q4_0"

    LIFESTYLE_KEYWORDS = {
        "entrepreneur": ["entrepreneur", "business", "startup", "tech", "office", "workspace", "предприниматель"],
        "family": ["family", "children", "kids", "parents", "семья", "дети", "семейный"],
        "traveler": ["traveler", "travel", "wanderlust", "adventure", "путешественник"],
        "artist": ["artist", "creative", "studio", "художник", "креативный", "творческий"],
        "minimalist": ["minimalist", "простота", "минималист"],
    }

    EMOTION_KEYWORDS = {
        "cozy": ["cozy", "warm", "comfortable", "утопительный", "уютный"],
        "dramatic": ["dramatic", "bold", "statement", "драматичный"],
        "calm": ["calm", "peaceful", "serene", "спокойный", "успокаивающий"],
        "energetic": ["energetic", "vibrant", "lively", "энергичный"],
        "luxurious": ["luxury", "premium", "elegant", "люкс", "премиальный"],
    }

    HOSPITALITY_KEYWORDS = {
        "hotel": ["hotel", "гостиница"],
        "resort": ["resort", "курорт"],
        "chalet": ["chalet", "шале"],
        "villa": ["villa", "вилла"],
        "boutique": ["boutique", "бутик"],
    }

    LUXURY_KEYWORDS = {
        "high": ["luxury", "premium", "grand", "opulent", "роскошь", "роскошный", "люкс"],
        "low": ["budget", "simple", "basic", "бюджетный"],
    }

    MATERIAL_KEYWORDS = ["marble", "wood", "oak", "brass", "steel", "concrete", "linen", "velvet", "мрамор", "дерево"]

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.model = model or self.PRIMARY_MODEL

    async def analyze(self, user_prompt: str, context: dict[str, Any] | None = None) -> DesignIntentProfile:
        if not user_prompt or not user_prompt.strip():
            return self._empty_profile()

        from core.config.loader import get_config
        config = get_config()
        if config.get("app.mock_mode", False):
            logger.info("[OllamaDesignReasoner] Mock mode active. Using rule-based fallback immediately.")
            return self._rule_based_fallback(user_prompt, context)

        prompt = f"Extract design intent to schema {OUTPUT_SCHEMA}. Input: {user_prompt}"

        try:
            response = await self._query_ollama(prompt)
            profile = self._parse_json_response(response)
            if profile is None:
                profile = await self._retry_fallback(user_prompt)
            if profile is None:
                profile = self._rule_based_fallback(user_prompt, context)
            self._log_trace(response, profile)
            return profile
        except Exception as e:
            logger.warning(f"[OllamaDesignReasoner] LLM failed, using fallback: {e}")
            return self._rule_based_fallback(user_prompt, context)

    async def _query_ollama(self, prompt: str) -> str:
        chat_url = f"{self.base_url}/api/chat"
        chat_payload = {
            "model": self.model,
            "messages": [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": prompt}],
            "stream": False,
            "keep_alive": -1,
        }

        async with httpx.AsyncClient(timeout=180.0, trust_env=False) as client:
            chat_response = await client.post(chat_url, json=chat_payload)
            chat_response.raise_for_status()
            data = chat_response.json()
            return data.get("message", {}).get("content", "")

    async def _retry_fallback(self, user_prompt: str) -> DesignIntentProfile | None:
        if self.model == self.PRIMARY_MODEL:
            prompt = f"Extract design intent to schema {OUTPUT_SCHEMA}. Input: {user_prompt}"
            try:
                old_model = self.model
                self.model = self.FALLBACK_MODEL
                response = await self._query_ollama(prompt)
                self.model = old_model
                return self._parse_json_response(response)
            except Exception as e:
                logger.warning(f"Fallback model failed: {e}")
                self.model = old_model
        return None

    def _parse_json_response(self, response: str) -> DesignIntentProfile | None:
        if not response:
            return None
        json_str = response.strip()
        if json_str.startswith("```json"):
            json_str = json_str[7:]
        if json_str.endswith("```"):
            json_str = json_str[:-3]
        json_str = json_str.strip()

        try:
            data = json.loads(json_str)
        except json.JSONDecodeError:
            return None

        # Flexible extraction - map various key names to schema
        room_type = self._extract_field(data, ["room_type", "space_type", "room", "room_type_name"], "")
        style_hint = self._extract_field(data, ["style_hint", "style", "styles", "aesthetic"], "")
        
        lifestyle = self._extract_array(data, ["lifestyle", "lifestyles"])
        emotion = self._extract_array(data, ["emotion", "emotions", "mood"])
        hospitality = self._extract_array(data, ["hospitality_inspiration", "hospitality", "venue", "venues"])
        materials = self._extract_array(data, ["materials", "material"])
        atmosphere = self._extract_array(data, ["atmosphere", "atmosphere_keywords"])
        
        # Extract room/type from nested structures
        if not room_type and isinstance(data.get("room_type"), list):
            room_type = data.get("room_type", [""])[0]
        if not style_hint and isinstance(data.get("style_hint"), list):
            style_hint = data.get("style_hint", [""])[0]

        # Detect luxury level from content if not present
        luxury = data.get("luxury_level", "")
        if not luxury or luxury not in ["low", "medium", "high"]:
            luxury = self._infer_luxury_level(data, response)

        # Build profile
        return DesignIntentProfile(
            room_type=str(room_type),
            style_hint=str(style_hint),
            lifestyle=lifestyle if isinstance(lifestyle, list) else [],
            emotion=emotion if isinstance(emotion, list) else [],
            hospitality_inspiration=hospitality if isinstance(hospitality, list) else [],
            luxury_level="low" if luxury == "low" else "high" if luxury == "high" else "medium",
            materials=materials if isinstance(materials, list) else [],
            atmosphere=atmosphere if isinstance(atmosphere, list) else [],
            design_goal=data.get("design_goal", ""),
            confidence=self._validate_confidence(data.get("confidence", {})),
        )

    def _extract_field(self, data: dict, keys: list, default: str = "") -> str:
        for key in keys:
            val = data.get(key)
            if val and isinstance(val, str):
                return val
            if val and isinstance(val, list) and val:
                return str(val[0])
        return default

    def _extract_array(self, data: dict, keys: list) -> list:
        for key in keys:
            val = data.get(key)
            if isinstance(val, list):
                return [str(v) for v in val if v]
            if isinstance(val, str):
                return [val]
        return []

    def _infer_luxury_level(self, data: dict, raw_response: str) -> str:
        combined = str(data).lower() + " " + raw_response.lower()
        for kw in self.LUXURY_KEYWORDS["high"]:
            if kw in combined:
                return "high"
        for kw in self.LUXURY_KEYWORDS["low"]:
            if kw in combined:
                return "low"
        return "medium"

    def _validate_confidence(self, conf: dict) -> dict[str, float]:
        if not isinstance(conf, dict):
            return {"lifestyle": 0.5, "emotion": 0.5, "materials": 0.5, "hospitality": 0.5}
        ls = conf.get("lifestyle")
        em = conf.get("emotion")
        mat = conf.get("materials")
        hos = conf.get("hospitality")
        return {
            "lifestyle": min(1.0, max(0.0, float(ls))) if ls is not None else 0.2,
            "emotion": min(1.0, max(0.0, float(em))) if em is not None else 0.2,
            "materials": min(1.0, max(0.0, float(mat))) if mat is not None else 0.2,
            "hospitality": min(1.0, max(0.0, float(hos))) if hos is not None else 0.2,
        }

    def _rule_based_fallback(self, user_prompt: str, context: dict[str, Any] | None = None) -> DesignIntentProfile:
        lower = user_prompt.lower()
        lifestyle = [lt for lt, kws in self.LIFESTYLE_KEYWORDS.items() if any(k in lower for k in kws)]
        emotion = [em for em, kws in self.EMOTION_KEYWORDS.items() if any(k in lower for k in kws)]
        hospitality = [v for v, kws in self.HOSPITALITY_KEYWORDS.items() if any(k in lower for k in kws)]
        luxury = "high" if any(k in lower for k in self.LUXURY_KEYWORDS["high"]) else "low" if any(k in lower for k in self.LUXURY_KEYWORDS["low"]) else "medium"
        materials = [m for m in self.MATERIAL_KEYWORDS if m in lower]

        room_type = (context.get("room_type") or "") if context else ""
        style_hint = (context.get("style_hint") or "") if context else ""

        return DesignIntentProfile(
            room_type=room_type,
            style_hint=style_hint,
            lifestyle=lifestyle,
            emotion=emotion,
            hospitality_inspiration=hospitality,
            luxury_level=luxury,
            materials=materials,
            atmosphere=[],
            design_goal=user_prompt[:100],
            confidence={
                "lifestyle": 0.5 if lifestyle else 0.2,
                "emotion": 0.5 if emotion else 0.2,
                "materials": 0.5 if materials else 0.2,
                "hospitality": 0.5 if hospitality else 0.2,
            },
        )

    def _log_trace(self, raw_response: str, profile: DesignIntentProfile):
        trace = {
            "provider": "ollama_design_reasoner",
            "model": self.model,
            "raw_llm_response": raw_response[:500],
            "parsed_profile": profile.model_dump(),
            "fallback_used": False,
        }
        logger.debug(f"DESIGN_BRAIN_TRACE: {json.dumps(trace, ensure_ascii=False)}")

    def _empty_profile(self) -> DesignIntentProfile:
        return DesignIntentProfile(
            room_type="", style_hint="", lifestyle=[], emotion=[], hospitality_inspiration=[],
            luxury_level="medium", materials=[], atmosphere=[], design_goal="",
            confidence={"lifestyle": 0.0, "emotion": 0.0, "materials": 0.0, "hospitality": 0.0}
        )

    async def get_model_info(self) -> dict[str, Any]:
        return {"provider": "ollama_design_reasoner", "model": self.model}