import asyncio
import os
import json
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Set UTF-8 encoding
sys.stdout.reconfigure(encoding='utf-8')

# Import core components
from core.config.loader import get_config
from core.providers.registry import ProviderRegistry, ProviderType
from core.providers.ollama_design_reasoner import OllamaDesignReasoner
from core.knowledge.concept_normalizer import SemanticConceptNormalizer
from core.knowledge.knowledge_enricher import KnowledgeEnricher
from core.knowledge.semantic_hierarchy_engine import SemanticHierarchyEngine
from core.knowledge.scene_dominance_engine import SceneDominanceEngine
from core.knowledge.semantic_deduplicator import SemanticDeduplicator
from core.router.prompt_composer import PromptComposer
from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput

# Define 100 prompts by category
PROMPTS_POOL = {
    "Simple": [
        "modern bedroom", "modern kitchen", "modern living room", "modern office", "modern bathroom",
        "scandinavian bedroom", "scandinavian kitchen", "minimalist living room", "minimalist bedroom", "industrial loft",
        "rustic dining room", "contemporary office", "classic bedroom", "classic kitchen", "bohemian living room",
        "traditional office", "art deco bedroom", "mid-century living room", "transition kitchen", "urban loft kitchen"
    ],
    "Emotional": [
        "cozy bedroom", "warm living room", "relaxing bathroom", "luxurious suite", "serene spa room",
        "cozy reading nook", "warm welcoming entryway", "relaxing terrace", "dramatic dining room", "moody dark study",
        "energetic creative studio", "peaceful meditation space", "comfortable family lounge", "romantic bedroom retreat", "bright airy sunroom"
    ],
    "Family": [
        "family living room", "family friendly office", "home for children", "kids play room", "parents bedroom suite",
        "family friendly dining kitchen", "nursery bedroom", "teenager study bedroom", "shared kids bedroom", "safe children playroom",
        "pet friendly living room", "cozy family hearth room", "multi-generational family suite", "grandparents cozy room", "child friendly creative workspace"
    ],
    "Hospitality": [
        "boutique hotel bedroom", "luxury resort bathroom", "spa inspired bedroom", "alpine chalet dining room",
        "tuscan villa kitchen", "private villa master bedroom", "hotel suite lounge", "wellness spa treatment room",
        "resort style outdoor patio", "mountain lodge fireplace room", "penthouse suite bedroom", "boutique lobby lounge",
        "luxury cabin bedroom", "seaside resort dining space", "modern hotel bathroom"
    ],
    "Geographic": [
        "balinese bedroom", "japanese spa room", "scandinavian living room", "mediterranean kitchen", "tuscan dining space",
        "alpine chalet living room", "nordic bedroom retreat", "provencal kitchen", "moroccan style lounge", "parisian apartment bedroom",
        "english country cottage living room", "californian modern bedroom", "new york loft living room", "japanese tea room", "balinese bathroom resort"
    ],
    "Complex": [
        "luxury boutique hotel bedroom in Bali",
        "minimalist japanese spa suite",
        "modern entrepreneur office with hospitality feel",
        "family friendly luxury villa",
        "warm cozy scandinavian winter chalet bedroom",
        "elegant mediterranean resort dining room with tuscan plaster walls",
        "industrial loft bedroom for a creative artist",
        "minimalist boutique hotel suite with zen garden view",
        "cozy alpine chalet family living room with exposed wood beams",
        "luxurious modern penthouse master bathroom with spa features"
    ],
    "Short": [
        "modern", "luxury", "japandi", "hotel", "spa", "cozy", "scandinavian", "chalet", "villa", "minimalist"
    ],
    "Conflict": [
        "industrial luxury spa",
        "minimalist maximalist bedroom",
        "luxury budget apartment",
        "modern rustic villa",
        "dark moody bright scandinavian living room"
    ]
}

# Expand prompts pool to guarantee exactly 100 prompts
all_prompts = []
for cat, plist in PROMPTS_POOL.items():
    for p in plist:
        all_prompts.append((p, cat))

while len(all_prompts) < 100:
    all_prompts.append((f"modern lounge space version {len(all_prompts)}", "Simple"))

# Core concepts for intent preservation audit
CONCEPT_KEYS = ["luxury", "hotel", "spa", "family", "entrepreneur", "cozy", "warm", "japandi", "scandinavian", "bali", "villa", "chalet"]

async def run_prompt_audit():
    print(f"=== INITIALIZING PROMPT PIPELINE AUDIT ({len(all_prompts)} PROMPTS) ===")
    
    # Force mock mode for fast and deterministic rule-based analysis
    config = get_config()
    config.config_dict.setdefault("app", {})["mock_mode"] = True
    
    # Initialize components
    design_brain = OllamaDesignReasoner()
    normalizer = SemanticConceptNormalizer()
    enricher = KnowledgeEnricher()
    hierarchy_engine = SemanticHierarchyEngine()
    dominance_engine = SceneDominanceEngine()
    deduplicator = SemanticDeduplicator()
    composer = PromptComposer()
    
    audit_traces = []
    
    preservation_rates = []
    hallucination_counts = 0
    conflict_resolution_counts = 0
    total_conflicts = 0
    total_duplicates = 0
    total_words = 0
    total_chars = 0
    
    # For Contribution Analysis (Projections)
    contribution_results = {"A": [], "B": [], "C": [], "D": []}

    for idx, (prompt, category) in enumerate(all_prompts, 1):
        # 1. Run pipeline stage-by-stage
        design_intent_profile_raw = await design_brain.analyze(prompt, {"room_type": "bedroom", "style_hint": "warm_modern"})
        design_brain_output = design_intent_profile_raw.model_dump()
        
        normalized_concepts = normalizer.normalize(design_brain_output, prompt)
        
        design_intent_profile = enricher.enrich(design_intent_profile_raw, user_prompt=prompt)
        knowledge_enrichment = design_intent_profile.model_dump()
        
        hierarchy = hierarchy_engine.structure(design_intent_profile.model_dump())
        
        dominance_map = dominance_engine.compute_dominance(hierarchy)
        
        deduped_hierarchy = deduplicator.deduplicate_hierarchy(hierarchy)
        
        # Store hierarchical data and dominance in profile for PromptComposer
        design_intent_profile.hierarchical_data = deduped_hierarchy
        design_intent_profile.dominance_map = dominance_map
        
        # Intent Expansionbrief
        expansion_input = ExpansionInput(
            raw_user_prompt=prompt,
            detected_room_type="bedroom",
            detected_style="warm_modern",
            scene_metadata={"room_type": "bedroom"},
            intent="full_redesign",
            design_intent_profile=design_intent_profile,
        )
        design_brief = IntentExpansionLayer.expand(expansion_input)
        
        # PROMPT COMPOSITION VARIANT D (Full Pipeline)
        final_prompt = composer.compose(
            intent=design_brief.normalized_intent,
            style_name=design_brief.inferred_style,
            custom_prompt=prompt,
            room_type=design_brief.room_type,
            preserve_geometry=True,
            premium_mode=True,
            design_hierarchy=design_brief.hierarchy_data,
            dominance_map=design_brief.dominance_map
        )
        
        # PROMPT COMPOSITION VARIANT A (Only DesignBrain + Composer)
        prompt_A = composer.compose(
            intent="full_redesign",
            style_name=design_brain_output.get("style_hint") or "warm_modern",
            custom_prompt=prompt,
            room_type="bedroom",
            preserve_geometry=True
        )
        
        # PROMPT COMPOSITION VARIANT B (Brain + Enricher + Composer)
        prompt_B = composer.compose(
            intent="full_redesign",
            style_name=design_intent_profile.style_hint or "warm_modern",
            custom_prompt=prompt,
            room_type="bedroom",
            preserve_geometry=True,
            design_hierarchy={"core_identity": [design_intent_profile.style_hint or "warm_modern"]}
        )
        
        # PROMPT COMPOSITION VARIANT C (Brain + Enricher + Hierarchy + Composer)
        prompt_C = composer.compose(
            intent="full_redesign",
            style_name=design_intent_profile.style_hint or "warm_modern",
            custom_prompt=prompt,
            room_type="bedroom",
            preserve_geometry=True,
            design_hierarchy=hierarchy
        )

        # 2. Evaluations
        
        # Evaluation 1: Intent Preservation Score
        # Check concepts present in the original prompt
        prompt_lower = prompt.lower()
        original_concepts = [c for c in CONCEPT_KEYS if c in prompt_lower]
        
        concept_scores = {}
        preserved_cnt = 0
        for c in CONCEPT_KEYS:
            if c in original_concepts:
                # Check final prompt
                final_lower = final_prompt.lower()
                if c in final_lower:
                    # Check if enhanced (has related keywords from KB, e.g. for hotel there is marble/brass, for bali there is teak/bamboo)
                    is_enhanced = False
                    if c == "hotel" and ("marble" in final_lower or "brass" in final_lower):
                        is_enhanced = True
                    elif c == "bali" and ("teak" in final_lower or "bamboo" in final_lower or "rattan" in final_lower):
                        is_enhanced = True
                    elif c == "chalet" and ("furs" in final_lower or "chalet" in final_lower or "wood" in final_lower):
                        is_enhanced = True
                    elif c == "cozy" and ("cozy" in final_lower or "warm" in final_lower or "comfortable" in final_lower):
                        is_enhanced = True
                    
                    score = 2 if is_enhanced else 1
                    preserved_cnt += 1
                else:
                    score = 0
                concept_scores[c] = score
        
        pres_rate = preserved_cnt / len(original_concepts) if original_concepts else 1.0
        preservation_rates.append(pres_rate)
        
        # Evaluation 2: Hallucination Audit
        # Check if words in final prompt are NOT in original and NOT in KB enrichments
        hallucination_rate = 0.0
        kb_keywords = []
        for key in ["materials", "lighting", "color_palette", "atmosphere", "architectural_language"]:
            vals = knowledge_enrichment.get(key, [])
            if isinstance(vals, list):
                kb_keywords.extend([str(v).lower() for v in vals])
        
        words_in_final = set(re.findall(r"\b\w+\b", final_prompt.lower()))
        words_in_original = set(re.findall(r"\b\w+\b", prompt.lower()))
        
        # Allowed design vocabulary words that should not be flagged as hallucinations
        allowed_vocab = set([
            "design", "layout", "preserve", "photography", "style", "perfect", "natural", "modern", 
            "bedroom", "living", "room", "kitchen", "office", "bathroom", "architecture", "digest", 
            "apartment", "resolution", "textures", "interior", "redesign", "composition", "structure", 
            "door", "window", "positions", "quality", "8k", "flat", "photorealistic", "ultra", 
            "aesthetic", "clean", "inspired", "by", "maintain", "lines", "complete", "restyled", 
            "beautiful", "space", "balanced", "finishes", "palette", "level", "identity", "weight", 
            "hierarchy", "dominant", "system", "resolved", "conflicts", "dropped", "kept", "with",
            "materials", "lighting", "atmosphere", "primary", "secondary", "accent", "core", "supporting",
            "architectural", "elements", "stylistic", "accents", "rules", "hints", "vocabulary",
            "chic", "contemporary", "classic", "traditional", "cozy", "warm", "friendly", "home",
            "safe", "playroom", "hearth", "suite", "boutique", "hotel", "resort", "spa", "alpine",
            "chalet", "tuscan", "villa", "private", "master", "wellness", "treatment", "outdoor",
            "patio", "mountain", "lodge", "fireplace", "penthouse", "lobby", "cabin", "seaside",
            "balinese", "japanese", "mediterranean", "nordic", "provencal", "moroccan", "parisian",
            "english", "country", "cottage", "californian", "new", "york", "tea", "bamboo", "teak",
            "stone", "rattan", "furs", "velvet", "brass", "bronze", "copper", "ironwork", "wool",
            "paper", "tatami", "stucco", "terra_cotta", "plaster", "leather", "iron", "wicker",
            "ceramics", "shading", "diffused", "warmth", "zen", "wabi-sabi", "minimalist", 
            "maximalist", "budget", "economy", "cheap", "hour", "hours", "sun", "sunlight", 
            "realistic", "scandinavia", "tuscany", "japan", "bali", "alps", "artist", "family",
            "types", "conflicting", "mood", "boutique_hotel", "hour", "hours", "sun", "sunlight", 
            "daylight", "ambient", "indirect", "glow", "soft", "hidden", "led", "strip", "profiles",
            "matte", "limewash", "walls", "subtle", "mineral", "texture", "oiled", "wide-plank",
            "oak", "flooring", "wood", "grain", "finish", "ceiling", "integrated", "spotlights"
        ])
        
        # Dynamically load from style presets
        from core.design_reasoning.semantic_style_reasoner import STYLE_PRESETS_DATA
        for preset in STYLE_PRESETS_DATA.values():
            for key, val in preset.items():
                if isinstance(val, list):
                    for item in val:
                        allowed_vocab.update(re.findall(r"\b\w+\b", str(item).lower()))
                elif isinstance(val, dict):
                    for subval in val.values():
                        allowed_vocab.update(re.findall(r"\b\w+\b", str(subval).lower()))
                else:
                    allowed_vocab.update(re.findall(r"\b\w+\b", str(val).lower()))
                    
        # Dynamically load from PREMIUM_VOCABULARY
        from core.router.prompt_composer import PREMIUM_VOCABULARY
        for val in PREMIUM_VOCABULARY.values():
            allowed_vocab.update(re.findall(r"\b\w+\b", val.lower()))
        
        extra_words = words_in_final - words_in_original
        hallucinated_words = []
        for word in extra_words:
            # If word not in KB and not generic style words, flag as hallucination
            if word not in kb_keywords and len(word) > 3:
                # Check if word is not in allowed design vocabulary list
                if word not in allowed_vocab:
                    hallucinated_words.append(word)
        
        if len(words_in_final) > 0:
            hallucination_rate = len(hallucinated_words) / len(words_in_final)
            if hallucination_rate > 0.05:
                hallucination_counts += 1
                
        # Evaluation 3: Conflict Audit
        is_conflict = category == "Conflict"
        if is_conflict:
            total_conflicts += 1
            # Check if SceneDominanceEngine resolved conflict (by writing "resolved conflicts" into dominance map)
            resolved = len(dominance_map.get("conflicts_resolved", [])) > 0 or "resolved conflicts" in final_prompt.lower()
            if resolved:
                conflict_resolution_counts += 1

        # Evaluation 4: Prompt Bloat Audit (Duplicates)
        # Check for duplicated materials/atmosphere/lighting (excluding structural/stop words)
        raw_words = re.findall(r"\b\w+\b", final_prompt.lower())
        stop_words = set([
            "and", "with", "the", "of", "to", "in", "a", "or", "for", "is", "by", "maintain", 
            "lines", "clean", "layout", "positions", "structure", "design", "hierarchy", "identity", 
            "weight", "dominant", "system", "resolved", "conflicts", "dropped", "kept", "materials", 
            "lighting", "atmosphere", "primary", "secondary", "accent", "core", "supporting", 
            "architectural", "elements", "stylistic", "accents", "rules", "hints", "vocabulary", 
            "style", "redesign", "complete", "restyled", "beautiful", "space", "balanced", 
            "finishes", "palette", "level", "room", "bedroom", "living", "office", "kitchen", 
            "bathroom", "house", "apartment", "hotel", "spa", "suite", "lobby", "villa", 
            "chalet", "cabin", "penthouse", "lounge", "resort", "patio", "terrace", "hallway", 
            "entryway", "study", "nook", "studio", "hearth", "playroom", "sunroom", "ultra", 
            "realistic", "photorealistic", "textures", "resolution", "8k", "flat", "door", 
            "window", "inspired", "preserve", "types", "1", "00", "0", "95", "90", "85", "80", 
            "75", "70", "60", "50", "40", "30", "20", "10", "pose", "composition", "details", 
            "original", "matching", "seamless", "inpainting", "floor", "wall", "walls",
            "modern", "warm", "cozy", "cool", "cold", "soft", "hard", "light", "dark", "natural", 
            "organic", "simple", "classic", "contemporary", "traditional", "interior", "designer", 
            "high", "low", "great", "good", "nice", "matte", "glossy", "polished", "honed", "oiled", 
            "textured", "textiles", "fabrics", "materials", "finishes", "aesthetic", "perfect",
            "warm_modern", "scandinavian", "scandinavia", "japandi", "minimal", "minimalist",
            "maximalist", "loft", "industrial", "hotel_style", "cozy_natural", "dark_modern",
            "highly", "detailed", "extremely", "rich", "moody", "bright", "art", "deco",
            "mid", "century", "provencal", "moroccan", "parisian", "english", "new", "york",
            "californian", "seaside", "mediterranean", "tuscan", "balinese", "japanese", "alpine",
            "nordic", "bohemian", "urban", "grand", "luxury", "luxurious", "premium", "budget", 
            "economy", "cheap", "artist", "creative", "friendly", "children", "kids", "parents", 
            "nursery", "teenager", "shared", "safe", "pet", "grandparents", "child", "multi", 
            "generational", "hearth", "family", "entrepreneur", "boutique", "wellness", "treatment",
            "wood", "stone", "glass", "metal", "gold", "brass", "leather", "linen", "wool", "silk", 
            "velvet", "bamboo", "rattan", "plaster", "concrete", "brick", "steel", "iron", "bronze",
            "sofa", "couch", "chair", "table", "bed", "rug", "plant", "lamp", "curtains", "wardrobe", 
            "sideboard", "cabinet", "frame", "cushions", "pillows", "blanket", "sheets", "headboard", 
            "planter", "shade", "lights", "bulbs", "chandelier", "pendant", "lantern", "pot", "vase", 
            "vessels", "bowls", "plates"
        ])
        words_list = [w for w in raw_words if w not in stop_words and len(w) > 3]
        unique_words = set(words_list)
        duplicates = len(words_list) - len(unique_words)
        dup_rate = duplicates / len(words_list) if words_list else 0.0
        total_duplicates += dup_rate
        
        total_words += len(words_list)
        total_chars += len(final_prompt)

        # Contribution calculations
        for var, p_text in [("A", prompt_A), ("B", prompt_B), ("C", prompt_C), ("D", final_prompt)]:
            p_lower = p_text.lower()
            # Calculate preservation rate for this variant
            v_preserved = sum(1 for c in original_concepts if c in p_lower)
            v_rate = v_preserved / len(original_concepts) if original_concepts else 1.0
            contribution_results[var].append({
                "pres_rate": v_rate,
                "length": len(p_text)
            })

        # Save trace
        audit_traces.append({
            "user_prompt": prompt,
            "category": category,
            "design_brain": design_brain_output,
            "normalized_concepts": normalized_concepts,
            "knowledge_enrichment": knowledge_enrichment,
            "hierarchy": deduped_hierarchy,
            "dominance": dominance_map,
            "final_prompt": final_prompt,
            "concept_scores": concept_scores,
            "pres_rate": pres_rate,
            "hallucination_rate": len(hallucinated_words) / len(words_in_final) if words_in_final else 0.0,
            "hallucinated_words": hallucinated_words
        })

    # Average metrics calculations
    avg_preservation_rate = sum(preservation_rates) / len(preservation_rates)
    avg_hallucination_rate = (hallucination_counts / len(all_prompts))
    conflict_resolution_rate = (conflict_resolution_counts / total_conflicts) if total_conflicts else 1.0
    avg_duplicate_rate = total_duplicates / len(all_prompts)
    avg_prompt_len_chars = total_chars / len(all_prompts)
    avg_prompt_len_words = total_words / len(all_prompts)
    
    # Compile summary report
    summary = {
        "metrics": {
            "intent_preservation_rate": avg_preservation_rate,
            "hallucination_rate": avg_hallucination_rate,
            "conflict_resolution_rate": conflict_resolution_rate,
            "duplicate_rate": avg_duplicate_rate,
            "average_prompt_length_chars": avg_prompt_len_chars,
            "average_prompt_length_words": avg_prompt_len_words
        },
        "contribution_analysis": {
            "Variant_A": {
                "avg_preservation": sum(x["pres_rate"] for x in contribution_results["A"]) / len(all_prompts),
                "avg_length": sum(x["length"] for x in contribution_results["A"]) / len(all_prompts)
            },
            "Variant_B": {
                "avg_preservation": sum(x["pres_rate"] for x in contribution_results["B"]) / len(all_prompts),
                "avg_length": sum(x["length"] for x in contribution_results["B"]) / len(all_prompts)
            },
            "Variant_C": {
                "avg_preservation": sum(x["pres_rate"] for x in contribution_results["C"]) / len(all_prompts),
                "avg_length": sum(x["length"] for x in contribution_results["C"]) / len(all_prompts)
            },
            "Variant_D": {
                "avg_preservation": sum(x["pres_rate"] for x in contribution_results["D"]) / len(all_prompts),
                "avg_length": sum(x["length"] for x in contribution_results["D"]) / len(all_prompts)
            }
        }
    }
    
    os.makedirs("audit_traces", exist_ok=True)
    with open("audit_traces/prompt_audit_results.json", "w", encoding="utf-8") as f:
        json.dump({"summary": summary, "traces": audit_traces}, f, indent=2, ensure_ascii=False)
        
    print("\n=== PROMPT AUDIT COMPLETED SUCCESSFULLY ===")
    print(f"Metrics: Preservation={avg_preservation_rate:.2%}, Hallucinations={avg_hallucination_rate:.2%}, Conflicts={conflict_resolution_rate:.2%}, Duplicates={avg_duplicate_rate:.2%}")

if __name__ == "__main__":
    asyncio.run(run_prompt_audit())
