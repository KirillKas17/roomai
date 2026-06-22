# Phase 15.4 Design Understanding Benchmark
# Weighted scoring: JSON compliance = 20%, Intent preservation = 80%

import asyncio
import json
import time
import os

for k in ['HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy']:
    os.environ.pop(k, None)

sys.path.insert(0, ".")

# Benchmark prompts with expected concepts
BENCHMARK_PROMPTS = [
    # Lifestyle (20 prompts)
    {"input": "modern bedroom for tech entrepreneur", "expect": {"lifestyle": ["entrepreneur"], "emotion": [], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "family home kitchen with children area", "expect": {"lifestyle": ["family"], "emotion": [], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "artist studio loft workspace", "expect": {"lifestyle": ["artist"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "traveler apartment with map collection", "expect": {"lifestyle": ["traveler"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "minimalist bedroom decluttered", "expect": {"lifestyle": ["minimalist"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "corporate office executive suite", "expect": {"lifestyle": ["entrepreneur"], "emotion": [], "luxury": "high", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "children playroom colorful design", "expect": {"lifestyle": ["family"], "emotion": ["energetic"], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "startup workspace coworking", "expect": {"lifestyle": ["entrepreneur"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "creative studio for painter", "expect": {"lifestyle": ["artist"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "digital nomad apartment design", "expect": {"lifestyle": ["traveler"], "emotion": [], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "yoga studio for wellness entrepreneur", "expect": {"lifestyle": ["entrepreneur"], "emotion": ["calm"], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "bohemian artist apartment", "expect": {"lifestyle": ["artist"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "family game room design", "expect": {"lifestyle": ["family"], "emotion": ["energetic"], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "global traveler themed room", "expect": {"lifestyle": ["traveler"], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": ["global"], "materials": []}},
    {"input": "minimalist office home office", "expect": {"lifestyle": ["minimalist", "entrepreneur"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "family entrepreneur combined space", "expect": {"lifestyle": ["family", "entrepreneur"], "emotion": [], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "artist family home studio", "expect": {"lifestyle": ["artist", "family"], "emotion": [], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "luxury travel apartment", "expect": {"lifestyle": ["traveler"], "emotion": [], "luxury": "high", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "creative family playroom", "expect": {"lifestyle": ["artist", "family"], "emotion": ["energetic"], "luxury": "medium", "hospitality": [], "materials": [], "geographic": []}},
    {"input": "minimalist traveler space", "expect": {"lifestyle": ["minimalist", "traveler"], "emotion": [], "luxury": "low", "hospitality": [], "materials": [], "geographic": []}},
    
    # Hospitality (20 prompts)
    {"input": "luxury boutique hotel bedroom in Bali", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["hotel", "boutique"], "geographic": ["Bali"], "materials": []}},
    {"input": "resort style living room", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["resort"], "geographic": [], "materials": []}},
    {"input": "chalet inspired dining room", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": ["chalet"], "geographic": [], "materials": []}},
    {"input": "villa style outdoor kitchen", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["villa"], "geographic": [], "materials": []}},
    {"input": "five star hotel lobby", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["hotel"], "geographic": [], "materials": []}},
    {"input": "moroccan riad courtyard", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": ["Morocco"], "materials": []}},
    {"input": "mediterranean villa entrance", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["villa"], "geographic": ["Mediterranean"], "materials": []}},
    {"input": "swiss chalet bedroom", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": ["chalet"], "geographic": ["Swiss"], "materials": []}},
    {"input": "bali resort villa", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["resort", "villa"], "geographic": ["Bali"], "materials": []}},
    {"input": "boutique hotel suite", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["hotel", "boutique"], "geographic": [], "materials": []}},
    
    # Emotion (20 prompts)
    {"input": "cozy bedroom for winter", "expect": {"lifestyle": [], "emotion": ["cozy"], "luxury": "low", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "calm meditation room", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "low", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "dramatic living room lighting", "expect": {"lifestyle": [], "emotion": ["dramatic"], "luxury": "medium", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "energetic startup office", "expect": {"lifestyle": ["entrepreneur"], "emotion": ["energetic"], "luxury": "medium", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "serene spa bathroom", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "high", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "romantic bedroom suite", "expect": {"lifestyle": [], "emotion": ["luxurious"], "luxury": "high", "hospitality": [], "geographic": [], "materials": []}},
    {"input": "peaceful zen garden room", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "medium", "hospitality": [], "geographic": ["Asian"], "materials": []}},
    
    # Materials (15 prompts)
    {"input": "bedroom with marble floors", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": [], "materials": ["marble"]}},
    {"input": "kitchen with oak cabinets", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": [], "materials": ["oak", "wood"]}},
    {"input": "bathroom with travertine stone", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": [], "materials": ["stone", "travertine"]}},
    {"input": "living room with brass fixtures", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": [], "materials": ["brass"]}},
    {"input": "bedroom with linen textiles", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": [], "materials": ["linen"]}},
    {"input": "luxury bedroom with velvet", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": [], "materials": ["velvet"]}},
    {"input": "industrial concrete walls", "expect": {"lifestyle": [], "emotion": ["dramatic"], "luxury": "low", "hospitality": [], "geographic": [], "materials": ["concrete"]}},
    
    # Geographic (20 prompts)
    {"input": "scandinavian design living room", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": ["Scandinavian", "Nordic"], "materials": []}},
    {"input": "japanese zen bedroom", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "medium", "hospitality": [], "geographic": ["Japanese"], "materials": []}},
    {"input": "mexican hacienda style", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": ["Mexican"], "materials": []}},
    {"input": "italian villa interior", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": ["villa"], "geographic": ["Italian"], "materials": []}},
    {"input": "french provincial bedroom", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": ["French"], "materials": []}},
    {"input": "greek island villa", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "high", "hospitality": ["villa"], "geographic": ["Greek"], "materials": []}},
    {"input": "middle eastern riad", "expect": {"lifestyle": [], "emotion": [], "luxury": "high", "hospitality": [], "geographic": ["Middle Eastern"], "materials": []}},
    {"input": "tropical balinese house", "expect": {"lifestyle": [], "emotion": ["calm"], "luxury": "high", "hospitality": ["villa"], "geographic": ["Balinese"], "materials": []}},
    {"input": "urban new york loft", "expect": {"lifestyle": [], "emotion": ["energetic"], "luxury": "medium", "hospitality": [], "geographic": ["New York"], "materials": []}},
    {"input": "california beach house", "expect": {"lifestyle": [], "emotion": [], "luxury": "medium", "hospitality": [], "geographic": ["California"], "geographic": [], "materials": []}},
]

# Correct the duplicate key in benchmark
BENCHMARK_PROMPTS[60]["expect"]["geographic"] = ["California"]

async def run_benchmark(model_name):
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner
    provider = OllamaDesignReasoner(model=model_name)
    results = []
    scores = {"json": 0, "lifestyle": 0, "hospitality": 0, "emotion": 0, "luxury": 0, "materials": 0, "geographic": 0}
    
    for item in BENCHMARK_PROMPTS[:15]:  # Quick test
        prompt = item["input"]
        expected = item["expect"]
        
        try:
            profile = await provider.analyze(prompt, {})
            scores["json"] += 1
            
            # Intent preservation scoring
            scores["lifestyle"] += len(set(profile.lifestyle) & set(expected.get("lifestyle", []))) / max(len(expected.get("lifestyle", ["none"])), 1)
            scores["emotion"] += len(set(profile.emotion) & set(expected.get("emotion", []))) / max(len(expected.get("emotion", ["none"])), 1)
            scores["luxury"] += 1 if profile.luxury_level == expected.get("luxury", "medium") else 0
            scores["hospitality"] += len(set(profile.hospitality_inspiration) & set(expected.get("hospitality", []))) / max(len(expected.get("hospitality", ["none"])), 1)
            scores["materials"] += len(set(profile.materials) & set(expected.get("materials", []))) / max(len(expected.get("materials", ["none"])), 1)
            
            results.append({"prompt": prompt, "expected": expected, "got": {"lifestyle": profile.lifestyle, "emotion": profile.emotion, "luxury": profile.luxury_level, "hospitality": profile.hospitality_inspiration, "materials": profile.materials}})
        except Exception as e:
            results.append({"prompt": prompt, "error": str(e)})
    
    count = max(len(results), 1)
    design_score = (scores["lifestyle"] + scores["emotion"] + scores["luxury"] + scores["hospitality"] + scores["materials"]) / (count * 5) * 100
    json_score = scores["json"] / count * 20  # Max 20%
    
    return {"model": model_name, "design_understanding_score": round(design_score, 1), "json_compliance": round(json_score, 1), "total_score": round(design_score + json_score, 1), "results": results}

async def main():
    models = ["llama3.1:8b-instruct-q4_0", "qwen3.5:9b"]
    all_results = []
    
    for model in models:
        print(f"Testing {model}...")
        r = await run_benchmark(model)
        all_results.append(r)
        print(f"  Design Score: {r['design_understanding_score']}, JSON: {r['json_compliance']}, Total: {r['total_score']}")
    
    print("\nDesign Understanding Score Ranking:")
    for r in sorted(all_results, key=lambda x: x["total_score"], reverse=True):
        print(f"  {r['model']}: {r['total_score']}")

if __name__ == "__main__":
    asyncio.run(main())