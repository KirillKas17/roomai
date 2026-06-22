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

STRICT_SYSTEM_PROMPT = (
    "You are an interior design intent analyst. "
    "Extract design intent from user input. "
    "Output ONLY JSON with these exact keys: "
    "room_type (string), style_hint (string), lifestyle (array), emotion (array), "
    "hospitality_inspiration (array), luxury_level (string: low/medium/high), "
    "materials (array), atmosphere (array), design_goal (string), "
    "confidence (object with lifestyle, emotion, materials, hospitality floats 0-1). "
    "No markdown. No explanations. No extra keys. JSON only."
)

STRICT_SCHEMA = ('{"room_type":"","style_hint":"","lifestyle":[],"emotion":[],'
                 '"hospitality_inspiration":[],"luxury_level":"medium","materials":[],'
                 '"atmosphere":[],"design_goal":"","confidence":{"lifestyle":0.5,"emotion":0.5,"materials":0.5,"hospitality":0.5}}')

TEST_PROMPTS = [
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
]

MODELS_TO_TEST = [
    "llama3.1:8b-instruct-q4_0",
    "qwen3:4b",
    "qwen3.5:9b",
]

async def test_model(model_name):
    import httpx
    results = []
    total_time = 0
    valid_count = 0
    
    for prompt in TEST_PROMPTS:
        start = time.time()
        try:
            async with httpx.AsyncClient(timeout=60.0, trust_env=False) as client:
                r = await client.post(
                    'http://127.0.0.1:11434/api/chat',
                    json={
                        'model': model_name,
                        'messages': [
                            {'role': 'system', 'content': STRICT_SYSTEM_PROMPT},
                            {'role': 'user', 'content': f'Return JSON for: {STRICT_SCHEMA}. Input: {prompt}'}
                        ],
                        'stream': False,
                        'keep_alive': -1
                    }
                )
                data = r.json()
                resp = data.get('message', {}).get('content', '')
                elapsed = time.time() - start
                total_time += elapsed
                
                # Check JSON validity
                try:
                    parsed = json.loads(resp)
                    if all(k in parsed for k in ['room_type', 'style_hint', 'lifestyle', 'emotion', 'luxury_level']):
                        valid_count += 1
                except:
                    parsed = None
                
                results.append({
                    'prompt': prompt,
                    'response': resp[:150],
                    'latency': round(elapsed, 2),
                    'valid': parsed is not None
                })
        except Exception as e:
            results.append({'prompt': prompt, 'response': f'ERROR: {e}', 'latency': 0, 'valid': False})
    
    return {
        'model': model_name,
        'avg_latency': round(total_time / len(TEST_PROMPTS), 2),
        'json_valid': f"{valid_count}/{len(TEST_PROMPTS)}",
        'results': results
    }

async def main():
    all_results = []
    for model in MODELS_TO_TEST:
        print(f"Testing {model}...")
        result = await test_model(model)
        all_results.append(result)
        print(f"  Avg: {result['avg_latency']}s, Valid: {result['json_valid']}")
    
    with open('model_audit.json', 'w', encoding='utf-8') as f:
        json.dump(all_results, f, ensure_ascii=False, indent=2)
    
    print("\nModel Audit Complete")
    for r in all_results:
        print(f"{r['model']}: {r['json_valid']} valid, {r['avg_latency']}s avg")

if __name__ == '__main__':
    asyncio.run(main())