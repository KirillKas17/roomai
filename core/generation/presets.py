from typing import Any

PRESETS: dict[str, dict[str, Any]] = {
    "preview": {
        "steps": 16,
        "cfg": 6.0,
        "resolution": 512,
        "strength": 0.6
    },
    "balanced": {
        "steps": 24,
        "cfg": 6.0,
        "resolution": 768,
        "strength": 0.75
    },
    "quality": {
        "steps": 30,
        "cfg": 6.0,
        "resolution": 768,
        "strength": 0.8
    },
    "premium": {
        "steps": 30,
        "cfg": 6.0,
        "resolution": 768,
        "strength": 0.8
    }
}

def get_preset(name: str = "premium") -> dict[str, Any]:
    return PRESETS.get(name, PRESETS["premium"])
