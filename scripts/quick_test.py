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

# Small test with llama3.1 which should be faster
REAL_LLM_PROMPTS = [
    "modern bedroom", "cozy bedroom", "luxury hotel",
]

async def main():
    provider = OllamaDesignReasoner(base_url="http://127.0.0.1:11434", model="llama3.1:8b-instruct-q4_0")
    results = []
    
    for prompt in REAL_LLM_PROMPTS:
        start = time.time()
        try:
            raw = await provider._query_ollama(f"Extract design intent as JSON to schema {OUTPUT_SCHEMA_HINT}\n\nInput: {prompt}")
            latency = time.time() - start
            profile = provider._parse_json_response(raw)
            print(f"Prompt: {prompt}")
            print(f"Time: {latency:.1f}s")
            print(f"Raw: {raw[:200]}")
            print(f"Profile: {profile.model_dump() if profile else 'None'}")
            print()
        except Exception as e:
            print(f"Error: {e}")

if __name__ == "__main__":
    asyncio.run(main())