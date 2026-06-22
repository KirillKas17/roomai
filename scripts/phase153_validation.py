# Phase 15.3 - 100 Prompt Validation
import asyncio
import json
import time
import os

for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

sys.path.insert(0, ".")

PROMPTS = [
    # English - 50
    "modern bedroom", "cozy bedroom for winter evenings", "luxury boutique hotel bedroom in Bali",
    "loft apartment for tech entrepreneur", "elegant family living room", "modern kitchen with oak cabinets",
    "dramatic living room with statement lighting", "calm meditation space", "family kitchen with breakfast bar",
    "entrepreneur workspace with city views", "boutique hotel lobby design", "minimalist bedroom with hidden storage",
    "warm modern family home", "creative studio for artist", "traveler apartment with world map",
    "spacious villa with ocean view", "rustic chalet in mountains", "urban penthouse with skyline",
    "scandinavian design living room", "industrial office space", "art deco dining room",
    "bohemian bedroom decor", "traditional japanese tea room", "moroccan riad courtyard",
    "mediterranean villa entrance", "nordic winter cabin", "artistic loft studio",
    "corporate boardroom design", "children playroom ideas", "minimalist home office setup",
    "vintage kitchen renovation", "spa inspired bathroom", "outdoor garden lounge",
    "home library study", "game room entertainment", "yoga studio interior",
    "wine cellar design", "music room acoustic", "home gym modern",
    "sunroom conservatory", "entryway foyer design", "pantry storage organization",
    "laundry room modern", "mudroom entry design", "walk in closet luxury",
    # Russian - 25
    "спальня для семьи с детьми", "роскошный отель на Бали", "лофт для художника в Берлине",
    "спокойная ванная комната в стиле japandi", "дизайнерский интерьер в стиле luxury",
    "уютный вечерний уголок", "деловой офис для предпринимателя", "семейная кухня с обеденной зоной",
    "детская комомната в скандинавском стиле", "luxury резорт на Мальдивах", "гостиничный лобби бутик",
    "арт студия в центре города", "уютный кабинет для работы", "современная гостиная",
    "экспозиционная галерея", "ресторан фьюжн кухни", "кофейня в индустриальном стиле",
    "спа салон премиум класса", "фитнес центр современный", "кинозал домашний",
    "игровая комната для подростка", "зона для йоги дома", "крытый сад интерьера",
    "домашний офис luxury", "объединенное помещение kitchen living",
    "терраса с видом на море", "водный стиль интерьера",
    # Luxury/Hospitality/Emotional - 25
    "grand ballroom event space", "premium penthouse with panoramic views", "opulent mansion foyer",
    "luxury yacht interior", "five star resort lobby", "boutique hotel suite design",
    "celebrity style bedroom", "gold and marble bathroom", "crystal chandelier dining hall",
    "private cinema luxury", "wine tasting room elegant", "rooftop bar design",
    "cozy winter cabin interior", "peaceful zen meditation room", "energetic startup office",
    "bold dramatic art space", "serene spa retreat", "relaxing beach villa",
    "romantic bedroom suite", "adventurous travel themed room", "creative artist workshop",
    "professonal lawyer office", "family friendly kitchen island", "minimalist decluttered space",
    "grand hotel corridor", "luxury apartment building lobby", "resort style pool area",
    "chalet inspired dining", "villa style outdoor kitchen", "boutique style retail shop",
    "hotel style breakfast nook",
]

async def main():
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    provider = OllamaDesignReasoner(model="llama3.1:8b-instruct-q4_0")
    
    results = []
    metrics = {"total": len(PROMPTS), "llm_used": 0, "json_valid": 0, "latencies": []}
    
    for prompt in PROMPTS[:20]:  # Start with 20 for quick test
        start = time.time()
        try:
            profile = await provider.analyze(prompt, {})
            latency = time.time() - start
            metrics["latencies"].append(latency)
            if profile.luxury_level in ["low", "medium", "high"]:
                metrics["llm_used"] += 1
                metrics["json_valid"] += 1
            results.append({"prompt": prompt, "luxury": profile.luxury_level, "hospitality": profile.hospitality_inspiration, "emotion": profile.emotion})
            print(f"OK: {prompt[:40]}... ({latency:.1f}s)")
        except Exception as e:
            print(f"FAIL: {prompt[:40]}... {e}")
    
    avg = sum(metrics["latencies"]) / len(metrics["latencies"]) if metrics["latencies"] else 0
    print(f"\nLLM used: {metrics['llm_used']}/{metrics['total']}, Avg: {avg:.2f}s")

if __name__ == "__main__":
    asyncio.run(main())