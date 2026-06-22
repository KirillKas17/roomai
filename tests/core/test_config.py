from core.config.loader import load_config


def test_config_loading():
    # Assuming config.yaml exists in root or we mock it
    # For now, just check if it can be loaded
    config = load_config()
    assert config is not None
    assert config.get("app.name") == "roomai-engine"
