# Phase 16 Validation
import asyncio
import json
import os
import sys

sys.path.insert(0, ".")
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

async def test_enrichment():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    
    test_cases = [
        ("luxury boutique hotel bedroom in Bali", "luxury boutique hotel bedroom in Bali"),
        ("modern kitchen with oak cabinets", "modern kitchen with oak cabinets"),
        ("cozy scandinavian living room", "cozy scandinavian living room"),
    ]
    
    for prompt, user_input in test_cases:
        profile = await provider.analyze(prompt, {})
        enriched = enricher.enrich(profile, user_prompt=user_input)
        print(f"\nInput: {prompt}")
        print(f"Materials: {enriched.materials[:8]}")
        print(f"Lighting: {enriched.lighting[:3]}")
        print(f"Geographic: {enriched.geographic_inspiration}")
        print(f"Hospitality enriched: {enriched.hospitality_inspiration}")

if __name__ == "__main__":
    asyncio.run(test_enrichment())