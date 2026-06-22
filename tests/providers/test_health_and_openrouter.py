import pytest
import time
import base64
from unittest.mock import patch, MagicMock, mock_open
from core.providers.health_manager import ProviderHealthManager
from providers.generation.openrouter_provider import OpenRouterGenerationProvider


def test_provider_health_manager_lifecycle():
    # Get manager instance
    manager = ProviderHealthManager(failure_threshold=2, cooldown_duration_sec=1.0)
    
    # Reset stats first
    manager.record_success("test_prov")
    
    assert manager.is_healthy("test_prov") is True
    
    # First failure
    manager.record_failure("test_prov", "First fail")
    assert manager.is_healthy("test_prov") is True
    
    # Second failure (trips circuit breaker)
    manager.record_failure("test_prov", "Second fail")
    assert manager.is_healthy("test_prov") is False
    assert manager.get_cooldown_remaining("test_prov") > 0.0
    
    # Wait for cooldown to expire
    time.sleep(1.1)
    
    # Should be healthy again on trial
    assert manager.is_healthy("test_prov") is True


@pytest.mark.asyncio
@patch("httpx.AsyncClient.post")
async def test_openrouter_generation_success_b64(mock_post):
    # Mock OpenRouter API response returning base64 image data
    dummy_b64 = base64_image = base64.b64encode(b"dummy_bytes").decode("utf-8")
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "data": [
            {"b64_json": dummy_b64}
        ]
    }
    mock_post.return_value = mock_response

    provider = OpenRouterGenerationProvider(api_key="fake_key", model_id="stabilityai/sdxl")
    
    # Temporary mock storage root
    with patch.object(provider, "storage_root", "data"):
        # We also mock file saving to prevent writing actual files or failing on directories
        with patch("builtins.open", mock_open()):
            with patch("os.makedirs"):
                res_path = await provider.generate_image(prompt="test prompt")
                assert "or_gen_" in res_path
