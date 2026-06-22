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
from core.providers.ollama_design_reasoner import OllamaDesignReasoner
from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput
from core.router.prompt_composer import PromptComposer
from core.providers.design_reasoner_provider import DesignIntentProfile

REAL_LLM_PROMPTS = [
    "modern bedroom",
    "cozy bedroom for winter evenings", 
    "luxury boutique hotel bedroom in Bali",
    "loft apartment for tech entrepreneur",
    "elegant family living room",
    "спальня для семьи с детьми",
    "роскошный отель на Бали",
    "лофт для художника в Берлине",
    "спокойная ванная комната в стиле japandi",
    "modern kitchen with oak cabinets",
    "dramatic living room with statement lighting",
    "calm meditation space",
    "family kitchen with breakfast bar",
    "entrepreneur workspace with city views",
    "boutique hotel lobby design",
    "minimalist bedroom with hidden storage",
    "warm modern family home",
    "дизайнерский интерьер в стиле luxury",
    "creative studio for artist",
    "traveler apartment with world map",
]

async def main():
    provider = OllamaDesignReasoner(base_url="http://127.0.0.1:11434", model="llama3.1:8b-instruct-q4_0")
    composer = PromptComposer()
    results = []
    metrics = {"total": 0, "llm_used": 0, "latencies": []}

    # Warm up model
    print("Warming up model...")
    try:
        await provider._query_ollama("hi")
    except: pass
    
    for prompt in REAL_LLM_PROMPTS:
        metrics["total"] += 1
        start = time.time()
        
        try:
            raw = await provider._query_ollama(f"Extract design intent as JSON. Input: {prompt}")
            latency = time.time() - start
            profile = provider._parse_json_response(raw) or provider._rule_based_fallback(prompt)
            is_llm = bool(raw) and latency < 180.0
            metrics["latencies"].append(latency)
        except Exception as e:
            raw = f"ERROR: {e}"
            profile = provider._rule_based_fallback(prompt)
            is_llm = False

        brief = IntentExpansionLayer.expand(ExpansionInput(
            raw_user_prompt=prompt, detected_room_type="bedroom", detected_style="modern", design_intent_profile=profile
        ))
        final = composer.compose(intent=brief.normalized_intent, style_name=brief.inferred_style, custom_prompt=prompt, room_type=brief.room_type, premium_mode=True)

        results.append({
            "prompt": prompt,
            "raw_llm_response": raw[:200],
            "latency_seconds": round(time.time() - start, 2),
            "profile": profile.model_dump(),
            "final_prompt": final[:200],
            "llm_used": is_llm,
        })
        print(f"[{metrics['total']}/{len(REAL_LLM_PROMPTS)}] LLM={'YES' if is_llm else 'NO'} ({time.time()-start:.1f}s)")
        if is_llm:
            metrics["llm_used"] += 1

    with open("llm_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    avg = sum(metrics["latencies"]) / len(metrics["latencies"]) if metrics["latencies"] else 0
    fail = "FAIL" if (metrics["total"] - metrics["llm_used"]) / metrics["total"] > 0.05 else "PASS"

    print("\n" + "=" * 60)
    print("VALIDATION COMPLETE")
    print(f"Total: {metrics['total']}, LLM: {metrics['llm_used']}, Fallback: {metrics['total']-metrics['llm_used']}")
    print(f"Avg latency: {avg:.2f}s, FAIL >5%: {fail}")

if __name__ == "__main__":
    asyncio.run(main())