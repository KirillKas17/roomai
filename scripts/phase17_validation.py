# Phase 17 Full Validation
import asyncio
import json
import os
import sys

sys.path.insert(0, ".")
for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

TEST_PROMPTS = [
    "luxury boutique hotel bedroom in Bali",
    "alpine chalet dining room",
    "tuscan villa kitchen",
    "japanese spa bedroom",
    "scandinavian minimalist living room",
    "modern entrepreneur office",
    "family friendly home office",
    "luxury resort bathroom",
    "mediterranean villa kitchen",
    "balinese resort suite",
]

async def run_validation():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    from core.knowledge.semantic_hierarchy_engine import SemanticHierarchyEngine
    from core.knowledge.semantic_deduplicator import SemanticDeduplicator
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    hierarchy_engine = SemanticHierarchyEngine()
    deduplicator = SemanticDeduplicator()
    
    results = {"total": len(TEST_PROMPTS), "hierarchy_built": 0, "materials_stratified": 0, "core_identity_set": 0}
    
    for prompt in TEST_PROMPTS:
        print(f"\n{'='*60}")
        print(f"TEST: {prompt}")
        print('='*60)
        
        profile = await provider.analyze(prompt, {})
        enriched = enricher.enrich(profile, user_prompt=prompt)
        enriched_dict = enriched.model_dump()
        
        hierarchy = hierarchy_engine.structure(enriched_dict)
        deduped = deduplicator.deduplicate_hierarchy(hierarchy)
        
        print(f"Core Identity: {deduped['core_identity'][:4]}")
        print(f"Materials Primary: {deduped['materials_primary'][:4]}")
        print(f"Materials Secondary: {deduped['materials_secondary'][:3]}")
        print(f"Atmosphere Core: {deduped['atmosphere_core'][:2]}")
        
        if deduped['core_identity']:
            results["core_identity_set"] += 1
        if deduped['materials_primary'] or deduped['materials_secondary']:
            results["materials_stratified"] += 1
        if deduped['core_identity'] and (deduped['materials_primary'] or deduped['atmosphere_core']):
            results["hierarchy_built"] += 1

    print(f"\n{'='*60}")
    print("FINAL REPORT")
    print('='*60)
    print(f"Hierarchy built rate: {results['hierarchy_built']}/{results['total']}")
    print(f"Materials stratified rate: {results['materials_stratified']}/{results['total']}")
    print(f"Core identity set rate: {results['core_identity_set']}/{results['total']}")

if __name__ == "__main__":
    asyncio.run(run_validation())