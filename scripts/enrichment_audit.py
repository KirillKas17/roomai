# Phase 16.5 Enrichment Impact Audit
import asyncio
import json
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')
sys.stdout = open(sys.stdout.fileno(), mode='w', encoding='utf-8', buffering=1)

for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

sys.path.insert(0, ".")

TEST_PROMPTS = [
    "luxury boutique hotel bedroom in Bali",
    "modern resort style living room",
    "alpine chalet dining room",
    "tuscan villa kitchen design",
    "family friendly entrepreneur office",
]

async def run_audit():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput
    from core.router.prompt_composer import PromptComposer
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    composer = PromptComposer()
    
    results = []
    
    for prompt in TEST_PROMPTS:
        profile = await provider.analyze(prompt, {"room_type": "bedroom", "style_hint": "modern"})
        
        brief_no = IntentExpansionLayer.expand(ExpansionInput(
            raw_user_prompt=prompt, detected_room_type="bedroom", detected_style="modern",
            design_intent_profile=profile,
        ))
        prompt_no = composer.compose(
            intent=brief_no.normalized_intent, style_name=brief_no.inferred_style,
            custom_prompt=prompt, room_type=brief_no.room_type, premium_mode=True,
        )
        
        enriched = enricher.enrich(profile, user_prompt=prompt)
        brief_yes = IntentExpansionLayer.expand(ExpansionInput(
            raw_user_prompt=prompt, detected_room_type="bedroom", detected_style="modern",
            design_intent_profile=enriched,
        ))
        prompt_yes = composer.compose(
            intent=brief_yes.normalized_intent, style_name=brief_yes.inferred_style,
            custom_prompt=prompt, room_type=brief_yes.room_type, premium_mode=True,
        )
        
        results.append({
            "prompt": prompt,
            "without": {"materials": len(brief_no.materials), "lighting": len(brief_no.lighting), "length": len(prompt_no)},
            "with": {"materials": len(brief_yes.materials), "lighting": len(brief_yes.lighting), "length": len(prompt_yes)},
        })
        
        print(f"Prompt: {prompt}")
        print(f"Without: {len(brief_no.materials)} mats, {len(brief_no.lighting)} lights")
        print(f"With: {len(brief_yes.materials)} mats, {len(brief_yes.lighting)} lights")
        print()
    
    total_mat = sum(r["with"]["materials"] - r["without"]["materials"] for r in results)
    total_light = sum(r["with"]["lighting"] - r["without"]["lighting"] for r in results)
    print(f"Total material delta: {total_mat}, lighting delta: {total_light}")

if __name__ == "__main__":
    asyncio.run(run_audit())