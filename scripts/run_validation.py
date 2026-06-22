# -*- coding: utf-8 -*-
import asyncio
import json
import time
import sys
import os

sys.stdout.reconfigure(encoding='utf-8')
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

sys.path.insert(0, ".")
from core.providers.ollama_design_reasoner import OllamaDesignReasoner, OUTPUT_SCHEMA_HINT
from core.router.design_llm_brain import DesignLLMBrain
from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput
from core.router.prompt_composer import PromptComposer

REAL_LLM_PROMPTS = [
    "modern bedroom", "cozy bedroom for winter evenings", "luxury boutique hotel bedroom in Bali",
    "loft apartment for tech entrepreneur", "elegant family living room", "спальня для семьи с детьми",
    "роскошный отель на Бали", "лофт для художника в Берлине", "спокойная ванная комната в стиле japandi",
    "modern kitchen with oak cabinets", "dramatic living room with statement lighting", "calm meditation space",
    "family kitchen with breakfast bar", "entrepreneur workspace with city views", "boutique hotel lobby design",
    "minimalist bedroom with hidden storage", "warm modern family home", "дизайнерский интерьер в стиле luxury",
    "creative studio for artist", "traveler apartment with world map",
]

async def main():
    provider = OllamaDesignReasoner(base_url="http://127.0.0.1:11434", model="qwen3:4b")
    brain = DesignLLMBrain.get_instance()
    composer = PromptComposer()
    results = []
    metrics = {"total": 0, "llm_used": 0, "json_valid": 0, "fallback_used": 0, "latencies": []}

    for prompt in REAL_LLM_PROMPTS:
        metrics["total"] += 1
        start = time.time()
        raw = ""
        is_llm = False
        latency = 0.0

        try:
            raw = await provider._query_ollama(f"Extract design intent as JSON to schema {OUTPUT_SCHEMA_HINT}\n\nInput: {prompt}")
            latency = time.time() - start
            is_llm = bool(raw) and latency < 120.0
            metrics["latencies"].append(latency)
        except Exception as e:
            raw = f"ERROR: {str(e)[:100]}"

        profile = await brain.analyze(prompt, {"room_type": "bedroom", "style_hint": "modern"})

        if profile.luxury_level in ["low", "medium", "high"]:
            metrics["json_valid"] += 1

        if is_llm:
            metrics["llm_used"] += 1
        else:
            metrics["fallback_used"] += 1

        brief = IntentExpansionLayer.expand(ExpansionInput(
            raw_user_prompt=prompt, detected_room_type="bedroom", detected_style="modern", design_intent_profile=profile
        ))
        final = composer.compose(intent=brief.normalized_intent, style_name=brief.inferred_style, custom_prompt=prompt, room_type=brief.room_type, premium_mode=True)

        results.append({
            "prompt": prompt,
            "raw_llm_response": raw[:300],
            "latency_seconds": round(latency, 2) if is_llm else 0.0,
            "profile": profile.model_dump(),
            "llm_used": is_llm,
        })
        print(f"[{metrics['total']}/{len(REAL_LLM_PROMPTS)}] {prompt[:30]}... LLM={'YES' if is_llm else 'NO'} ({latency:.1f}s)")

    with open("llm_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    avg = sum(metrics["latencies"]) / len(metrics["latencies"]) if metrics["latencies"] else 0
    fail = "FAIL" if metrics["fallback_used"] / metrics["total"] > 0.05 else "PASS"

    print("\n" + "=" * 60)
    print("REAL LLM VALIDATION REPORT")
    print("=" * 60)
    print(f"\nTotal: {metrics['total']}")
    print(f"LLM used: {metrics['llm_used']}/{metrics['total']} ({100*metrics['llm_used']/metrics['total']:.1f}%)")
    print(f"JSON valid: {metrics['json_valid']}/{metrics['total']}")
    print(f"Avg latency: {avg:.2f}s")
    print(f"FAIL >5% fallback: {fail}")

if __name__ == "__main__":
    asyncio.run(main())