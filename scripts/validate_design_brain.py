"""
Phase 15.1 — Design Brain Validation Script

Runs 50-100 real-world prompts through the Design Intelligence system.
Measures JSON validity, intent preservation, and signal detection rates.
"""
import asyncio
import json
from typing import Any

from core.router.design_llm_brain import DesignLLMBrain
from core.providers.design_reasoner_provider import DesignIntentProfile
from core.router.intent_expansion_layer import IntentExpansionLayer, ExpansionInput
from core.router.prompt_composer import PromptComposer


PROMPTS = [
    # BASIC - Simple English
    "modern bedroom",
    "cozy bedroom",
    "living room",
    "kitchen design",
    "bathroom renovation",
    "office space",
    "apartment interior",

    # BASIC - Simple Russian
    "спальня",
    "гостиная",
    "кухня",
    "ванная комната",
    "офис",
    "уютный интерьер",

    # INTERMEDIATE - English with style hints
    "scandinavian bedroom",
    "japandi living room",
    "luxury bedroom with marble floors",
    "loft apartment with exposed brick",
    "minimalist kitchen design",
    "warm modern living room",
    "dark modern office",

    # INTERMEDIATE - Russian with style hints
    "скандинавский интерьер",
    "джапанди спальня",
    "лофт квартира",
    "минималистичный дизайн",
    "теплый модерн гостиная",

    # ADVANCED - Luxury prompts
    "luxury boutique hotel bedroom in Bali",
    "premium penthouse with panoramic views",
    "opulent mansion foyer",
    "grand ballroom design",
    "high-end designer kitchen",

    # ADVANCED - Family prompts
    "family living room for children",
    "kids bedroom with play area",
    "family kitchen with island",
    "parents bedroom retreat",

    # ADVANCED - Entrepreneur prompts
    "tech startup office",
    "entrepreneur workspace",
    "modern coworking space",
    "home office for business",

    # ADVANCED - Emotional prompts
    "cozy bedroom for winter evenings",
    "dramatic living room with statement lighting",
    "calm spa-like bathroom",
    "energetic creative studio",
    "peaceful meditation room",

    # DESIGNER-GRADE - Complex English
    "luxury boutique hotel bedroom in Bali with teak wood and marble accents",
    "scandinavian family home with children's playroom and reading nook",
    "japandi office for tech entrepreneur with zen meditation corner",
    "modern apartment for digital nomad with travel memorabilia display",
    "industrial loft for artist with large studio windows",

    # DESIGNER-GRADE - Complex Russian
    "роскошный отель на Бали с бamboo и teak",
    "семейный интерьер с детским уголком",
    "лофт для предпринимателя с креативной зоной",
    "уютная спальня для семьи с мраморными полами",
    "джапанди офис с zen атмосферой",

    # Mixed language prompts
    "бутик отель в стиле luxury",
    "family семья bedroom",

    # Edge cases
    "bedroom with oak furniture and linen textiles",
    "living room with warm ambient lighting",
    "home office with brass fixtures",
]


def classify_prompt(prompt: str) -> str:
    """Classify prompt complexity level."""
    has_luxury = any(word in prompt.lower() for word in ["luxury", "premium", "opulent", "роскошь", "люкс"])
    has_hospitality = any(word in prompt.lower() for word in ["hotel", "resort", "villa", "boutique", "отель", "гостиница"])
    has_family = any(word in prompt.lower() for word in ["family", "children", "kids", "семья", "дети"])
    has_entrepreneur = any(word in prompt.lower() for word in ["entrepreneur", "office", "workspace", "предприниматель", "офис"])
    has_emotion = any(word in prompt.lower() for word in ["cozy", "dramatic", "calm", "energetic", "уютный", "драматичный", "спокойный"])
    word_count = len(prompt.split())
    has_materials = any(word in prompt.lower() for word in ["marble", "oak", "wood", "brass", "мрамор", "дерево", "бронза"])

    if word_count >= 12 or (has_luxury and has_hospitality) or (has_materials and has_emotion and has_family):
        return "DESIGNER-GRADE"
    if word_count >= 6 or has_luxury or has_hospitality or has_emotion:
        return "ADVANCED"
    if word_count >= 3:
        return "INTERMEDIATE"
    return "BASIC"


async def run_validation():
    brain = DesignLLMBrain.get_instance()
    composer = PromptComposer()

    results = []
    metrics = {
        "total": 0,
        "json_valid": 0,
        "luxury_detected": 0,
        "hospitality_detected": 0,
        "family_detected": 0,
        "entrepreneur_detected": 0,
        "emotion_detected": 0,
        "materials_detected": 0,
        "classified": {"BASIC": 0, "INTERMEDIATE": 0, "ADVANCED": 0, "DESIGNER-GRADE": 0},
    }

    for prompt in PROMPTS:
        metrics["total"] += 1
        classification = classify_prompt(prompt)
        metrics["classified"][classification] += 1

        profile = await brain.analyze(prompt, {"room_type": "bedroom", "style_hint": "modern"})

        if profile.luxury_level in ("low", "medium", "high"):
            metrics["json_valid"] += 1

        if profile.luxury_level == "high":
            metrics["luxury_detected"] += 1

        if profile.hospitality_inspiration:
            metrics["hospitality_detected"] += 1

        if "family" in profile.lifestyle:
            metrics["family_detected"] += 1

        if "entrepreneur" in profile.lifestyle:
            metrics["entrepreneur_detected"] += 1

        if profile.emotion:
            metrics["emotion_detected"] += 1

        if profile.materials:
            metrics["materials_detected"] += 1

        expansion_input = ExpansionInput(
            raw_user_prompt=prompt,
            detected_room_type="bedroom",
            detected_style="modern",
            design_intent_profile=profile,
        )
        design_brief = IntentExpansionLayer.expand(expansion_input)
        final_prompt = composer.compose(
            intent=design_brief.normalized_intent,
            style_name=design_brief.inferred_style,
            custom_prompt=prompt,
            room_type=design_brief.room_type,
            premium_mode=True,
        )

        results.append({
            "prompt": prompt,
            "classification": classification,
            "profile": profile.model_dump(),
            "brief": design_brief.to_dict(),
            "final_prompt": final_prompt,
        })

    print("\n" + "=" * 60)
    print("DESIGN BRAIN VALIDATION REPORT")
    print("=" * 60)
    print(f"\nTotal prompts: {metrics['total']}")
    print(f"JSON valid: {metrics['json_valid']}/{metrics['total']} ({100 * metrics['json_valid'] / metrics['total']:.1f}%)")
    print(f"Luxury detection: {metrics['luxury_detected']}/{metrics['total']} ({100 * metrics['luxury_detected'] / metrics['total']:.1f}%)")
    print(f"Hospitality detection: {metrics['hospitality_detected']}/{metrics['total']} ({100 * metrics['hospitality_detected'] / metrics['total']:.1f}%)")
    print(f"Family detection: {metrics['family_detected']}/{metrics['total']} ({100 * metrics['family_detected'] / metrics['total']:.1f}%)")
    print(f"Entrepreneur detection: {metrics['entrepreneur_detected']}/{metrics['total']} ({100 * metrics['entrepreneur_detected'] / metrics['total']:.1f}%)")
    print(f"Emotion detection: {metrics['emotion_detected']}/{metrics['total']} ({100 * metrics['emotion_detected'] / metrics['total']:.1f}%)")
    print(f"Material extraction: {metrics['materials_detected']}/{metrics['total']} ({100 * metrics['materials_detected'] / metrics['total']:.1f}%)")
    print(f"\nClassification distribution:")
    for level, count in metrics["classified"].items():
        print(f"  {level}: {count}")

    # Write detailed results to file
    with open("validation_results.json", "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)

    print("\nDetailed results written to validation_results.json")
    return metrics, results


if __name__ == "__main__":
    asyncio.run(run_validation())