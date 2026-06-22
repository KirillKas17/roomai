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
from providers.generation.local_basic_provider import LocalBasicProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider
from providers.vision.depth_provider import DepthProvider
from providers.vision.style_provider import StyleProvider
from providers.vision.scene_classifier_provider import SceneClassifierProvider
from providers.llm.ollama_provider import OllamaProvider
from providers.llm.openrouter_provider import OpenRouterProvider
from providers.llm.fallback_provider import FallbackLLMProvider
from core.providers.ollama_design_reasoner import OllamaDesignReasoner

# Import DB and Repository
from core.database.session import AsyncSessionLocal, engine
from core.database.models import Base
from core.product_intelligence.manager import ProductIntelligenceService
from core.database.repositories.product_repository import ProductRepository

SCENARIOS = {
    "Scenario_A": {
        "user_prompt": "make my bedroom modern",
        "intent": "full_redesign",
        "style": "modern",
        "params": {}
    },
    "Scenario_B": {
        "user_prompt": "turn this into luxury boutique hotel bedroom in Bali",
        "intent": "full_redesign",
        "style": "luxury",
        "params": {}
    },
    "Scenario_C": {
        "user_prompt": "replace sofa with modern beige Scandinavian sofa",
        "intent": "replace_object",
        "style": "scandinavian",
        "params": {"object_type": "sofa"}
    },
    "Scenario_D": {
        "user_prompt": "modern",
        "intent": "full_redesign",
        "style": "modern",
        "params": {}
    }
}

async def execute_scenarios():
    print("=== STARTING USER JOURNEY SIMULATION AUDIT ===")
    
    # 1. Configuration setup
    config = get_config()
    config.config_dict.setdefault("app", {})["mock_mode"] = True
    config.config_dict.setdefault("generation", {})["allow_local_generation"] = True
    
    # 2. Register providers
    registry = ProviderRegistry.get_instance()
    for p_type in [ProviderType.GENERATION, ProviderType.VISION, ProviderType.LLM]:
        registry._providers[p_type] = {}
        
    registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root="data"))
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    registry.register(ProviderType.VISION, "style", StyleProvider())
    registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())
    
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

    # 3. Ensure DB initialized
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        
    # 4. Initialize Product Intelligence Service
    pi_service = ProductIntelligenceService.get_instance()
    await pi_service.load()

    # 5. Create test input image
    os.makedirs('data/uploads', exist_ok=True)
    room_img = np.zeros((512, 512, 3), dtype=np.uint8)
    room_img[342:512, :, :] = [200, 190, 180] # Floor
    room_img[170:342, :, :] = [220, 215, 210] # Walls
    room_img[:170, :, :] = [230, 230, 230]     # Ceiling
    room_img[350:450, 50:200, :] = [100, 80, 50] # Sofa
    Image.fromarray(room_img).save('data/uploads/audit_input.png')
    
    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)
    
    scenario_logs = {}
    
    for sc_id, sc_info in SCENARIOS.items():
        print(f"\n>>> Executing Journey Scenario: {sc_id}...")
        project_id = uuid.uuid4()
        task_id = uuid.uuid4()
        trace_id = f"prod-audit-{sc_id}"
        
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
        
        # Run generation pipeline
        await executor.execute(task)
        
        # Read the generated trace from audit_traces
        # In generation_stage.py we mapped the file names based on keywords:
        prompt_lower = sc_info["user_prompt"].lower()
        if "beautiful" in prompt_lower:
            map_name = "scenario_1"
        elif "modern" in prompt_lower and "sofa" not in prompt_lower:
            map_name = "scenario_2" if sc_id == "Scenario_A" else "scenario_unknown"
        elif "bali" in prompt_lower:
            map_name = "scenario_3"
        elif "entrepreneur" in prompt_lower:
            map_name = "scenario_4"
        elif "cozy" in prompt_lower:
            map_name = "scenario_5"
        elif "elegant" in prompt_lower:
            map_name = "scenario_6"
        elif "japanese" in prompt_lower:
            map_name = "scenario_7"
        elif "replace" in prompt_lower or "sofa" in prompt_lower:
            map_name = "scenario_8"
        elif "remove" in prompt_lower:
            map_name = "scenario_9"
        elif "chalet" in prompt_lower:
            map_name = "scenario_10"
        else:
            map_name = "scenario_2" # "modern" prompt fallback
            
        trace_path = os.path.join("audit_traces", f"{map_name}.json")
        
        trace_data = {}
        if os.path.exists(trace_path):
            with open(trace_path, "r", encoding="utf-8") as f:
                trace_data = json.load(f)
        else:
            print(f"Warning: Trace path not found: {trace_path}")
            
        # Perform Product Matching and Composition against real database
        matches_log = []
        shopping_list_log = {}
        feedback_log = {}
        
        async with AsyncSessionLocal() as db_session:
            # Let's test matching for "sofa"
            scene_object_mock = type('obj', (object,), {
                "object_id": "sofa_1",
                "label": "sofa",
                "bbox": [10.0, 10.0, 100.0, 100.0],
                "color": "beige",
                "material": "fabric",
                "style": sc_info["style"],
                "model_dump": lambda: {"object_id": "sofa_1", "label": "sofa", "color": "beige", "style": sc_info["style"]}
            })()
            
            # Match
            match_res = await pi_service.match_object(
                scene_object=scene_object_mock,
                session=db_session,
                top_k=3
            )
            matches_log = match_res.get("matches", [])
            
            # Compose shopping list
            scene_graph_mock = {
                "room_type": "bedroom",
                "objects": [
                    {"object_id": "sofa_1", "label": "sofa", "bbox": [10.0, 10.0, 100.0, 100.0]},
                    {"object_id": "bed_1", "label": "bed", "bbox": [150.0, 150.0, 300.0, 300.0]}
                ]
            }
            compose_res = await pi_service.compose_room(
                scene_graph=scene_graph_mock,
                session=db_session,
                budget_preset="balanced"
            )
            shopping_list_log = {
                "room_total_price": compose_res.get("room_total_price"),
                "items": compose_res.get("items", [])
            }
            
            # Feedback click loop
            if matches_log:
                target_prod_id = matches_log[0]["product_id"]
                feedback = await pi_service.log_click(
                    product_id=target_prod_id,
                    session=db_session,
                    task_id=str(task_id),
                    object_id="sofa_1",
                    position=1,
                    session_id=f"audit-session-{uuid.uuid4().hex[:6]}"
                )
                feedback_log = feedback
                print(f"  Dynamic click feedback registered for {target_prod_id}")
                
        scenario_logs[sc_id] = {
            "user_prompt": sc_info["user_prompt"],
            "pipeline_status": task.status,
            "pipeline_metadata": task.result.get("metadata", {}),
            "trace_data": trace_data,
            "product_matching": matches_log,
            "shopping_list": shopping_list_log,
            "feedback_loop": feedback_log
        }
        
    # Write simulation log
    output_path = "audit_traces/production_audit_run.json"
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(scenario_logs, f, indent=2, ensure_ascii=False, default=str)
    print(f"Simulation Audit logs compiled successfully at {output_path}")

if __name__ == "__main__":
    asyncio.run(execute_scenarios())
