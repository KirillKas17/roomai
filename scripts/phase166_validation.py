# Phase 16.6 Full Validation
import asyncio
import json
import os
import sys

sys.path.insert(0, ".")
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

TEST_PROMPTS = [
    ("luxury boutique hotel bedroom in Bali", "boutique_hotel, bali", "teak, linen, natural_stone, resort atmosphere"),
    ("alpine chalet dining room", "chalet, alps", "wood, stone, mountain atmosphere, warm ambient"),
    ("tuscan villa kitchen", "villa, tuscany", "travertine, terracotta, aged wood, mediterranean atmosphere"),
    ("family friendly entrepreneur office", "family, entrepreneur preserved", "no false hospitality enrichment"),
    ("luxury resort bathroom", "resort, spa", "teak, linen, natural_stone, resort atmosphere"),
    ("japanese spa bedroom", "spa, japan", "wood, bamboo, stone, calm atmosphere"),
    ("scandinavian chalet living room", "chalet, scandinavia", "wood, wool, stone, mountain atmosphere"),
    ("mediterranean villa kitchen", "villa, mediterranean", "stone, wood, stucco, mediterranean atmosphere"),
    ("balinese resort suite", "resort, bali", "teak, linen, natural_stone, tropical atmosphere"),
    ("executive entrepreneur office", "entrepreneur preserved", "no false hospitality enrichment"),
]

async def run_validation():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    from core.knowledge.concept_normalizer import SemanticConceptNormalizer
    from core.knowledge.semantic_deduplicator import SemanticDeduplicator
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    normalizer = SemanticConceptNormalizer()
    deduplicator = SemanticDeduplicator()
    
    results = {"signals_preserved": 0, "kb_activated": 0, "total": len(TEST_PROMPTS), "dedup_reduced": 0}
    
    for prompt, expected_activation, expected_enrichment in TEST_PROMPTS:
        print(f"\n{'='*80}")
        print(f"VALIDATING: {prompt}")
        print('='*80)
        
        profile = await provider.analyze(prompt, {})
        profile_dict = profile.model_dump()
        
        print(f"[STAGE] LLM hospitality_inspiration: {profile.hospitality_inspiration}")
        print(f"[STAGE] LLM style_hint: {profile.style_hint}")
        
        normalized = normalizer.normalize(profile_dict, prompt)
        print(f"[STAGE] Normalized hospitality: {normalized['hospitality_inspiration']}")
        print(f"[STAGE] Normalized geographic: {normalized['geographic_inspiration']}")
        
        enriched = enricher.enrich(profile, user_prompt=prompt)
        enriched_dict = enriched.model_dump()
        
        print(f"[STAGE] Enriched materials ({len(enriched.materials)}): {enriched.materials}")
        
        # Deduplicate
        deduped = deduplicator.deduplicate(enriched_dict)
        print(f"[STAGE] Deduplicated materials ({len(deduped['materials'])}): {deduped['materials']}")
        
        # Count metrics
        if len(deduped['materials']) < len(enriched.materials):
            results["dedup_reduced"] += 1
        if normalized["hospitality_inspiration"] or normalized["geographic_inspiration"]:
            results["kb_activated"] += 1
        if profile.lifestyle or profile.hospitality_inspiration or enriched.materials:
            results["signals_preserved"] += 1

    print(f"\n{'='*80}")
    print("FINAL REPORT")
    print('='*80)
    print(f"Signal preservation rate: {results['signals_preserved']}/{results['total']}")
    print(f"KB activation rate: {results['kb_activated']}/{results['total']}")
    print(f"Deduplication rate: {results['dedup_reduced']}/{results['total']}")

if __name__ == "__main__":
    asyncio.run(run_validation())