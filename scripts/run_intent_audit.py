import asyncio
import os
import json
import uuid
import sys
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Import core components
from core.config.loader import get_config
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.providers.registry import ProviderRegistry, ProviderType
from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType

# Import providers
from providers.generation.horde_provider import AIHordeProvider
from providers.generation.local_basic_provider import LocalBasicProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider
from providers.vision.depth_provider import DepthProvider

# Define scenarios and signals to verify
SCENARIOS = {
    "scenario_1": {
        "user_prompt": "Make this bedroom beautiful",
        "intent": "full_redesign",
        "style": "beautiful",
        "params": {},
        "target_signals": ["beautiful", "bedroom"]
    },
    "scenario_2": {
        "user_prompt": "Make this bedroom modern",
        "intent": "full_redesign",
        "style": "modern",
        "params": {},
        "target_signals": ["modern", "bedroom"]
    },
    "scenario_3": {
        "user_prompt": "Make this room look like a luxury boutique hotel in Bali",
        "intent": "full_redesign",
        "style": "luxury",
        "params": {},
        "target_signals": ["luxury", "boutique hotel", "bali", "hospitality", "resort atmosphere"]
    },
    "scenario_4": {
        "user_prompt": "Create a bedroom for a young successful entrepreneur",
        "intent": "full_redesign",
        "style": "modern",
        "params": {},
        "target_signals": ["young", "entrepreneur", "successful"]
    },
    "scenario_5": {
        "user_prompt": "Create a cozy bedroom for winter evenings",
        "intent": "full_redesign",
        "style": "cozy_natural",
        "params": {},
        "target_signals": ["cozy", "winter", "warmth", "comfort"]
    },
    "scenario_6": {
        "user_prompt": "Create an elegant bedroom for a wealthy family",
        "intent": "full_redesign",
        "style": "luxury",
        "params": {},
        "target_signals": ["family", "wealthy", "elegant", "luxury"]
    },
    "scenario_7": {
        "user_prompt": "Create a Japanese spa-inspired bedroom",
        "intent": "full_redesign",
        "style": "japandi",
        "params": {},
        "target_signals": ["japanese", "spa", "wellness", "serenity", "natural materials"]
    },
    "scenario_8": {
        "user_prompt": "Replace sofa with a modern light beige modular sofa",
        "intent": "replace_object",
        "style": "warm_modern",
        "params": {"object_type": "sofa"},
        "target_signals": ["replace", "sofa", "light beige", "modular", "modern"]
    },
    "scenario_9": {
        "user_prompt": "Remove television",
        "intent": "remove_object",
        "style": "warm_modern",
        "params": {"object_type": "television"},
        "target_signals": ["remove television", "restore wall", "restore surrounding surfaces", "preserve room geometry"]
    },
    "scenario_10": {
        "user_prompt": "Make this room feel like a five star alpine chalet",
        "intent": "full_redesign",
        "style": "rustic",
        "params": {},
        "target_signals": ["five star", "alpine", "chalet", "luxury", "mountain atmosphere"]
    }
}

# Richness categories for evaluation
RICHNESS_KEYWORDS = {
    "materials": ["wood", "oak", "timber", "travertine", "marble", "linen", "velvet", "bouclé", "brass", "stone", "limewash", "concrete", "steel", "glass", "plaster", "leather"],
    "lighting": ["lighting", "light", "spotlights", "led", "glow", "indirect", "ambient", "illumination", "natural", "shadows", "sunlight", "warm"],
    "furniture": ["sofa", "couch", "chair", "table", "bed", "headboard", "rug", "wardrobe", "credenza", "nightstand", "armchair", "seating", "furniture"],
    "atmosphere": ["cozy", "warm", "serene", "calm", "elegant", "comfortable", "moody", "dramatic", "welcoming", "zen", "peaceful", "relaxing", "luxury", "hospitality", "spa", "retreat"],
    "architectural": ["lines", "layout", "door", "window", "structure", "ceiling", "walls", "floor", "plank", "beams", "open-plan", "geometry", "space", "architectural", "contemporary", "modernist"]
}

GENERICITY_KEYWORDS = ["beautiful room", "modern room", "nice interior", "high quality", "8k", "photorealistic", "ultra-realistic", "beautiful interior", "nice room", "good quality"]

def check_signal_in_text(signal: str, text: str) -> bool:
    text_lower = text.lower()
    sig_lower = signal.lower()
    
    # Specific signal mappings to be flexible
    if sig_lower == "boutique hotel":
        return "boutique" in text_lower and "hotel" in text_lower
    elif sig_lower == "resort atmosphere":
        return "resort" in text_lower
    elif sig_lower == "mountain atmosphere":
        return "mountain" in text_lower or "chalet" in text_lower or "alpine" in text_lower
    elif sig_lower == "natural materials":
        return any(m in text_lower for m in ["wood", "oak", "stone", "linen", "natural"])
    elif sig_lower == "remove television":
        return "empty space" in text_lower or "remove" in text_lower or "background" in text_lower or "clean floor" in text_lower
    elif sig_lower == "restore wall":
        return "wall" in text_lower
    elif sig_lower == "restore surrounding surfaces":
        return "background" in text_lower or "floor" in text_lower or "wall" in text_lower
    elif sig_lower == "preserve room geometry":
        return "original" in text_lower or "lighting" in text_lower or "geometry" in text_lower or "floor" in text_lower or "wall" in text_lower
    elif sig_lower == "five star":
        return "five star" in text_lower or "luxury" in text_lower or "chalet" in text_lower or "alpine" in text_lower
    elif sig_lower == "wealthy":
        return "luxury" in text_lower or "high-end" in text_lower or "elegant" in text_lower
    elif sig_lower == "successful":
        return "entrepreneur" in text_lower or "modern" in text_lower or "apartment" in text_lower or "digest" in text_lower
    
    # General word token check
    words = sig_lower.split()
    return all(word in text_lower for word in words)

async def run_audit():
    # 1. Force Mock Mode for faster local run & offline compatibility
    config = get_config()
    config.config_dict.setdefault("app", {})["mock_mode"] = True
    config.config_dict.setdefault("generation", {})["allow_local_generation"] = True
    
    # 2. Register all required providers (matching main.py)
    registry = ProviderRegistry.get_instance()
    # Unregister existing to avoid collision
    for p_type in [ProviderType.GENERATION, ProviderType.VISION, ProviderType.LLM]:
        registry._providers[p_type] = {}
        
    registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root="data"))
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    
    from providers.vision.style_provider import StyleProvider
    from providers.vision.scene_classifier_provider import SceneClassifierProvider
    from providers.llm.ollama_provider import OllamaProvider
    from providers.llm.openrouter_provider import OpenRouterProvider
    from providers.llm.fallback_provider import FallbackLLMProvider
    from core.providers.ollama_design_reasoner import OllamaDesignReasoner

    registry.register(ProviderType.VISION, "style", StyleProvider())
    registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())
    
    # LLM
    ollama_url = config.get("llm.ollama.url", "http://localhost:11434")
    ollama_model = config.get("llm.ollama.model", "llama3")
    ollama_provider = OllamaProvider(base_url=ollama_url, model=ollama_model)
    design_reasoner = OllamaDesignReasoner(base_url=ollama_url, model="qwen2.5:14b-instruct")
    openrouter_provider = OpenRouterProvider()
    llm_provider = FallbackLLMProvider(primary=openrouter_provider, secondary=ollama_provider)
    
    registry.register(ProviderType.LLM, "ollama", ollama_provider)
    registry.register(ProviderType.LLM, "ollama_design_reasoner", design_reasoner)
    registry.register(ProviderType.LLM, "openrouter", openrouter_provider)
    registry.register(ProviderType.LLM, "fallback", llm_provider, is_default=True)

    # Init DB
    from core.database.models import Base
    from core.database.session import engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    
    # Create test input image
    os.makedirs('data/uploads', exist_ok=True)
    room_img = np.zeros((512, 512, 3), dtype=np.uint8)
    room_img[342:512, :, :] = [200, 190, 180] # Floor
    room_img[170:342, :, :] = [220, 215, 210] # Walls
    room_img[:170, :, :] = [230, 230, 230]     # Ceiling
    room_img[350:450, 50:200, :] = [100, 80, 50] # Sofa
    Image.fromarray(room_img).save('data/uploads/audit_input.png')
    
    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)
    
    results = {}
    
    # Run Scenarios
    for sc_id, sc_info in SCENARIOS.items():
        print(f"Running scenario: {sc_id} - '{sc_info['user_prompt']}'")
        project_id = uuid.uuid4()
        task_id = uuid.uuid4()
        trace_id = f"audit-{sc_id}"
        
        payload = GenerationRequest(
            project_id=project_id,
            intent=sc_info["intent"],
            style=sc_info["style"],
            image_path="uploads/audit_input.png",
            prompt=sc_info["user_prompt"],
            request_analysis=True,
            params={
                "steps": 10,
                "resolution": 512,
                **sc_info["params"]
            }
        )
        
        task = TaskDTO(
            id=task_id,
            project_id=project_id,
            type=TaskType.GENERATE,
            trace_id=trace_id,
            payload=payload
        )
        
        await executor.execute(task)
        
        # Read the generated trace file
        trace_path = os.path.join("audit_traces", f"{sc_id}.json")
        if not os.path.exists(trace_path):
            print(f"ERROR: Trace file not found for {sc_id} at {trace_path}")
            continue
            
        with open(trace_path, "r", encoding="utf-8") as f:
            trace_data = json.load(f)
            
        final_prompt = trace_data["final_prompt"]
        
        # Calculate Intent Preservation Score
        target_signals = sc_info["target_signals"]
        preserved = []
        lost = []
        for sig in target_signals:
            if check_signal_in_text(sig, final_prompt):
                preserved.append(sig)
            else:
                lost.append(sig)
                
        preservation_score = len(preserved) / len(target_signals) if target_signals else 1.0
        
        # Calculate Richness Score
        richness_cnt = 0
        matched_categories = []
        for cat, keywords in RICHNESS_KEYWORDS.items():
            if any(kw in final_prompt.lower() for kw in keywords):
                richness_cnt += 2
                matched_categories.append(cat)
        richness_score = min(richness_cnt, 10)
        
        # Calculate Genericity Score
        generic_matches = [g for g in GENERICITY_KEYWORDS if g in final_prompt.lower()]
        genericity_score = len(generic_matches)
        
        results[sc_id] = {
            "user_prompt": sc_info["user_prompt"],
            "final_prompt": final_prompt,
            "target_signals": target_signals,
            "preserved_signals": preserved,
            "lost_signals": lost,
            "preservation_score": preservation_score,
            "richness_score": richness_score,
            "matched_categories": matched_categories,
            "genericity_score": genericity_score,
            "trace_data": trace_data
        }
        print(f"  Preservation Score: {preservation_score:.2%}")
        print(f"  Richness Score: {richness_score}/10")
        print(f"  Genericity Score: {genericity_score}")
        print(f"  Lost Signals: {lost}")
        print("-" * 50)
        
    # Write summary
    summary_path = "audit_traces/summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2, ensure_ascii=False)
    print(f"Summary written to {summary_path}")

if __name__ == "__main__":
    asyncio.run(run_audit())
