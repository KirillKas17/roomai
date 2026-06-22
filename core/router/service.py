import json

from api.dto.models import PromptPlan
from core.logging.logger import get_logger
from providers.llm.base import BaseLLMProvider

logger = get_logger()

class PromptRouter:
    def __init__(self, llm_provider: BaseLLMProvider):
        self.llm_provider = llm_provider

    async def route_prompt(self, prompt: str) -> PromptPlan:
        system_prompt = (
            "You are an interior design AI assistant. Parse the user prompt into a JSON object "
            "with the following fields: intent (string), targets (list of strings), "
            "preserve (list of strings), style_keywords (list of strings). "
            "CRITICAL RULES: \n"
            "1. NEVER touch window geometry or the view outside unless explicitly instructed.\n"
            "2. NEVER change room geometry (walls, ceiling positions) without explicit user instructions.\n"
            "3. Output ONLY valid JSON."
        )
        
        raw_response = await self.llm_provider.generate_text(prompt, system_prompt=system_prompt)
        
        try:
            # Basic parsing, might need more robust regex if LLM chatters
            data = json.loads(raw_response)
            return PromptPlan(**data)
        except Exception as e:
            logger.error(f"Failed to parse prompt plan: {e}")
            # Fallback plan
            return PromptPlan(intent="unknown", style_keywords=["minimalist"])

class PromptPlanValidator:
    @staticmethod
    def validate(plan: PromptPlan) -> bool:
        return bool(plan.intent)
