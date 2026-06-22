from unittest.mock import AsyncMock

import pytest

from api.dto.models import PromptPlan
from core.router.service import PromptRouter


@pytest.mark.asyncio
async def test_prompt_router_success():
    mock_llm = AsyncMock()
    mock_llm.generate_text.return_value = (
        '{"intent": "redesign", "targets": ["walls", "floor"], '
        '"preserve": ["furniture"], "style_keywords": ["modern"]}'
    )
    
    router = PromptRouter(mock_llm)
    plan = await router.route_prompt("Paint walls blue and change floor to oak")
    
    assert isinstance(plan, PromptPlan)
    assert plan.intent == "redesign"
    assert "walls" in plan.targets
    assert "modern" in plan.style_keywords

@pytest.mark.asyncio
async def test_prompt_router_fallback():
    mock_llm = AsyncMock()
    mock_llm.generate_text.return_value = "invalid json"
    
    router = PromptRouter(mock_llm)
    plan = await router.route_prompt("Some prompt")
    
    assert isinstance(plan, PromptPlan)
    assert plan.intent == "unknown"
