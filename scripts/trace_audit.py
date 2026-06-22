# Full Trace Audit - 4 prompts
import asyncio
import os
import sys

sys.stdout.reconfigure(encoding='utf-8')

for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

sys.path.insert(0, ".")

TEST_PROMPTS = [
    "luxury boutique hotel bedroom in Bali",
    "alpine chalet dining room",
    "tuscan villa kitchen",
    "family friendly entrepreneur office",
]

async def run_trace():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner, OUTPUT_SCHEMA
    from core.knowledge.knowledge_enricher import KnowledgeEnricher
    from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput
    from core.router.prompt_composer import PromptComposer
    
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    enricher = KnowledgeEnricher()
    composer = PromptComposer()
    
    for prompt in TEST_PROMPTS:
        print(f"\n{'='*80}")
        print(f"TRACING: {prompt}")
        print('='*80)
        
        # Stage 1: User Prompt
        print(f"\n[STAGE 1] RAW USER PROMPT: {prompt}")
        
        # Stage 2: LLM Response
        llm_response = await provider._query_ollama(f"Extract design intent to schema {OUTPUT_SCHEMA}. Input: {prompt}")
        print(f"\n[STAGE 2] RAW LLM RESPONSE:")
        print(llm_response[:400])
        
        # Stage 3: Parsed Profile
        profile = provider._parse_json_response(llm_response)
        print(f"\n[STAGE 3] PARSED DesignIntentProfile:")
        print(f"  room_type: {profile.room_type}")
        print(f"  style_hint: {profile.style_hint}")
        print(f"  hospitality_inspiration: {profile.hospitality_inspiration}")
        print(f"  geographic_inspiration: {profile.geographic_inspiration}")
        print(f"  lifestyle: {profile.lifestyle}")
        print(f"  emotion: {profile.emotion}")
        print(f"  luxury_level: {profile.luxury_level}")
        print(f"  materials: {profile.materials}")
        
        # Stage 4: Enricher Input
        print(f"\n[STAGE 4] KnowledgeEnricher INPUT:")
        print(f"  Input profile materials: {profile.materials}")
        print(f"  Input profile lighting: {profile.lighting}")
        
        # Stage 5: Enricher Detection
        hosp_matches = enricher._detect_hospitality(profile.hospitality_inspiration)
        geo_matches = enricher._detect_geography(prompt)
        print(f"\n[STAGE 5] KnowledgeEnricher MATCHES:")
        print(f"  hospitality archetypes detected: {hosp_matches}")
        print(f"  geographic profiles detected: {geo_matches}")
        
        # Stage 6: Enricher Output
        enriched = enricher.enrich(profile, user_prompt=prompt)
        print(f"\n[STAGE 6] KnowledgeEnricher OUTPUT:")
        print(f"  geographic_inspiration: {enriched.geographic_inspiration}")
        print(f"  materials (enriched): {enriched.materials}")
        print(f"  lighting (enriched): {enriched.lighting}")
        
        # Stage 7: PromptComposer Input
        print(f"\n[STAGE 7] PromptComposer INPUT (DesignBrief):")
        brief = IntentExpansionLayer.expand(ExpansionInput(
            raw_user_prompt=prompt, detected_room_type=enriched.room_type or "bedroom",
            detected_style=enriched.style_hint or "modern", design_intent_profile=enriched
        ))
        print(f"  inferred_style: {brief.inferred_style}")
        print(f"  room_type: {brief.room_type}")
        print(f"  materials: {brief.materials}")
        print(f"  lighting: {brief.lighting}")
        
        # Stage 8: Final Prompt
        final = composer.compose(
            intent=brief.normalized_intent, style_name=brief.inferred_style,
            custom_prompt=prompt, room_type=brief.room_type, premium_mode=True
        )
        print(f"\n[STAGE 8] FINAL PROMPT:")
        print(final[:500])

if __name__ == "__main__":
    asyncio.run(run_trace())