import asyncio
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
    "luxury resort bathroom",
    "mediterranean villa kitchen",
    "balinese resort suite",
    "executive office with luxury feel",
]

async def run_validation():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    from core.knowledge.semantic_hierarchy_engine import SemanticHierarchyEngine
    from core.knowledge.scene_dominance_engine import SceneDominanceEngine
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    hierarchy_engine = SemanticHierarchyEngine()
    dominance_engine = SceneDominanceEngine()
    
    results = {"total": len(TEST_PROMPTS), "dominant_material_set": 0, "dominant_lighting_set": 0}
    
    output = []
    for prompt in TEST_PROMPTS:
        profile = await provider.analyze(prompt, {})
        enriched = enricher.enrich(profile, user_prompt=prompt)
        enriched_dict = enriched.model_dump()
        hierarchy = hierarchy_engine.structure(enriched_dict)
        dominance = dominance_engine.compute_dominance(hierarchy)
        
        if dominance['dominant_material']:
            results["dominant_material_set"] += 1
        if dominance['dominant_lighting']:
            results["dominant_lighting_set"] += 1
        
        output.append(f"{prompt[:40]:40} | dom_mat={dominance['dominant_material'] or 'NONE':12} | dom_light={dominance['dominant_lighting'] or 'NONE'}")
    
    with open("scripts/phase18_results.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(output))
        f.write(f"\n\nFINAL REPORT\n")
        f.write(f"Dominant material rate: {results['dominant_material_set']}/{results['total']}\n")
        f.write(f"Dominant lighting rate: {results['dominant_lighting_set']}/{results['total']}\n")

if __name__ == "__main__":
    asyncio.run(run_validation())