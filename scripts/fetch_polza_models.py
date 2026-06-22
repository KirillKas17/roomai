#!/usr/bin/env python3
"""
Polza.ai Model Registry Fetcher
Fetches available AI models from Polza.ai API and displays them.
"""
import os
import sys
import json
import time
import logging
from typing import Any
from collections import defaultdict

try:
    import httpx
except ImportError:
    print("ERROR: httpx required. Install: pip install httpx")
    sys.exit(1)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("polza_fetcher")

BASE_URL = "https://polza.ai/api/v1"
MODELS_ENDPOINT = f"{BASE_URL}/models"
MAX_RETRIES = 3
BASE_DELAY = 1.0  # seconds


class PolzaApiError(Exception):
    def __init__(self, code: str, message: str, status: int, raw: Any = None):
        self.code = code
        self.message = message
        self.status = status
        self.raw = raw
        super().__init__(f"[{code}] {message} (HTTP {status})")


def _sleep_with_backoff(attempt: int) -> None:
    delay = BASE_DELAY * (2 ** attempt)
    logger.info(f"Retrying in {delay:.1f}s (attempt {attempt + 1}/{MAX_RETRIES})")
    time.sleep(delay)


def fetch_models(api_key: str, model_type: str | None = None) -> dict[str, Any]:
    """
    Fetch models from Polza.ai with exponential backoff retry.
    """
    headers = {"Authorization": f"Bearer {api_key}"}
    params = {}
    if model_type:
        params["type"] = model_type

    last_error = None

    for attempt in range(MAX_RETRIES):
        try:
            with httpx.Client(timeout=30.0) as client:
                response = client.get(MODELS_ENDPOINT, headers=headers, params=params)

            # Handle specific HTTP codes
            if response.status_code == 401:
                raise PolzaApiError("UNAUTHORIZED", "Invalid API key", 401, response.text)
            elif response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "60")
                logger.warning(f"Rate limited. Retry-After: {retry_after}")
                _sleep_with_backoff(attempt)
                continue
            elif response.status_code >= 500:
                raise PolzaApiError("SERVER_ERROR", f"Polza.ai server error: {response.status_code}", response.status_code, response.text)

            response.raise_for_status()
            return response.json()

        except (httpx.ConnectError, httpx.TimeoutException) as exc:
            last_error = exc
            logger.warning(f"Connection error: {exc}")
            _sleep_with_backoff(attempt)
        except PolzaApiError:
            raise
        except Exception as exc:
            last_error = exc
            logger.warning(f"Unexpected error: {exc}")
            _sleep_with_backoff(attempt)

    raise PolzaApiError("FETCH_FAILED", f"Failed after {MAX_RETRIES} retries", 0, str(last_error))


def extract_model_fields(raw_model: dict[str, Any]) -> dict[str, Any]:
    """
    Extract and normalize fields from raw Polza model response.
    Does NOT assume schema — uses .get() everywhere.
    """
    return {
        "id": raw_model.get("id") or raw_model.get("model_id") or raw_model.get("name", "unknown"),
        "name": raw_model.get("name") or raw_model.get("id", "unnamed"),
        "type": raw_model.get("type") or raw_model.get("model_type") or "unknown",
        "provider": raw_model.get("provider") or "polza",
        "capabilities": raw_model.get("capabilities") or raw_model.get("features") or [],
        "pricing": raw_model.get("pricing") or raw_model.get("pricing_info"),
        "contextLength": raw_model.get("context_length") or raw_model.get("contextWindow") or raw_model.get("max_tokens"),
        "input_modalities": raw_model.get("input_modalities") or raw_model.get("input_types") or [],
        "output_modalities": raw_model.get("output_modalities") or raw_model.get("output_types") or [],
        "raw": raw_model,
    }


def infer_capabilities(model: dict[str, Any]) -> list[str]:
    """
    Map model metadata to capability tags based on type and modalities.
    Rule-based inference from available metadata only.
    """
    caps = []
    model_type = (model.get("type") or "").lower()
    input_modalities = [m.lower() for m in (model.get("input_modalities") or [])]
    output_modalities = [m.lower() for m in (model.get("output_modalities") or [])]

    # Chat / LLM
    if model_type in ("chat", "llm", "text"):
        caps.extend(["LLM_INTENT_PARSER", "GENERAL_CHAT"])

    # Image generation
    if model_type in ("image", "img2img", "txt2img"):
        caps.append("IMAGE_TXT2IMG")
        if "image" in input_modalities or model_type in ("img2img", "inpaint"):
            caps.append("IMAGE_I2I")
        if "mask" in input_modalities or model_type == "inpaint":
            caps.append("IMAGE_INPAINT")

    # Vision / multimodal
    if "image" in input_modalities or "vision" in input_modalities:
        caps.extend(["OBJECT_DETECTION", "MASK_GENERATION"])

    # Audio
    if model_type in ("audio", "tts", "stt"):
        if "text" in output_modalities:
            caps.append("AUDIO_STT")
        if "audio" in output_modalities:
            caps.append("AUDIO_TTS")

    # Video
    if model_type in ("video",):
        caps.append("VIDEO_GENERATION")

    # Embedding
    if model_type in ("embedding", "embed"):
        caps.append("EMBEDDING")

    return caps


def normalize_models(raw_response: dict[str, Any]) -> list[dict[str, Any]]:
    """
    Normalize raw Polza response into internal model schema.
    """
    raw_models = raw_response.get("models") or raw_response.get("data") or raw_response
    if isinstance(raw_models, dict):
        raw_models = list(raw_models.values())

    normalized = []
    for raw in raw_models:
        if not isinstance(raw, dict):
            continue
        model = extract_model_fields(raw)
        model["capabilities"] = infer_capabilities(model)
        normalized.append(model)
    return normalized


def print_section(title: str) -> None:
    print(f"\n{'=' * 60}")
    print(f"  {title}")
    print(f"{'=' * 60}")


def print_model_table(models: list[dict[str, Any]]) -> None:
    """Print a clean table of models."""
    if not models:
        print("  (no models)")
        return

    print(f"  {'ID':<30} {'Type':<12} {'Provider':<10} {'Capabilities'}")
    print(f"  {'-' * 30} {'-' * 12} {'-' * 10} {'-' * 30}")
    for m in models:
        caps = ", ".join(m.get("capabilities", [])) or "—"
        print(f"  {m['id']:<30} {m['type']:<12} {m['provider']:<10} {caps}")


def group_models(models: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """Group models by type category."""
    groups = defaultdict(list)
    for m in models:
        t = (m.get("type") or "unknown").lower()
        if t in ("chat", "llm", "text"):
            groups["Chat"].append(m)
        elif t in ("image", "img2img", "txt2img", "inpaint"):
            groups["Image"].append(m)
        elif "image" in (m.get("input_modalities") or []):
            groups["Vision / Multimodal"].append(m)
        elif t in ("audio", "tts", "stt"):
            groups["Audio"].append(m)
        elif t in ("video",):
            groups["Video"].append(m)
        else:
            groups["Other"].append(m)
    return dict(groups)


def main() -> None:
    api_key = os.environ.get("POLZA_API_KEY", "")
    if not api_key:
        print("ERROR: Set POLZA_API_KEY environment variable")
        sys.exit(1)

    model_type_filter = os.environ.get("POLZA_MODEL_TYPE")  # optional: chat, image, etc.

    # Fetch
    logger.info(f"Fetching models from {MODELS_ENDPOINT}" + (f" (type={model_type_filter})" if model_type_filter else ""))
    try:
        raw = fetch_models(api_key, model_type=model_type_filter)
    except PolzaApiError as exc:
        print(f"\nFATAL: {exc.code} — {exc.message}")
        if exc.raw:
            print(f"Raw response: {exc.raw[:500]}")
        sys.exit(1)

    # A. Raw response
    print_section("A. RAW API RESPONSE")
    print(json.dumps(raw, indent=2, ensure_ascii=False)[:3000])
    if len(json.dumps(raw)) > 3000:
        print(f"\n... (truncated, total {len(json.dumps(raw))} chars)")

    # B. Normalized table
    models = normalize_models(raw)
    print_section(f"B. NORMALIZED MODELS ({len(models)} total)")
    print_model_table(models)

    # C. Grouped view
    print_section("C. GROUPED BY TYPE")
    groups = group_models(models)
    for group_name, group_models in groups.items():
        print(f"\n  [{group_name}] ({len(group_models)} models)")
        print_model_table(group_models)

    # D. Capability routing table
    print_section("D. CAPABILITY ROUTING TABLE")
    caps_map = defaultdict(list)
    for m in models:
        for cap in m.get("capabilities", []):
            caps_map[cap].append(m["id"])
    for cap, ids in sorted(caps_map.items()):
        print(f"  {cap}:")
        for mid in ids:
            print(f"    - {mid}")


if __name__ == "__main__":
    main()
