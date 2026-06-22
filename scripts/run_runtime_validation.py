import asyncio
import json
import os
import time
import uuid
from datetime import datetime
from PIL import Image
import numpy as np

# Добавляем корневую директорию проекта в sys.path
import sys
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from core.config.loader import get_config
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.database.session import AsyncSessionLocal
from core.database.models import Base, Project as DBProject, Task as DBTask
from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType

# 10 сценариев для тестирования
SCENARIOS = [
    {
        "name": "sofa_replacement",
        "prompt": "Replace the old sofa with a white modular sofa",
        "style": "minimalist",
        "intent": "replace_object",
        "image": "uploads/living_room.jpg",
        "params": {"object_type": "sofa"}
    },
    {
        "name": "cafe_cozy",
        "prompt": "Make this dark cafe look cozy and warm Scandinavian style",
        "style": "scandinavian",
        "intent": "change_style",
        "image": "uploads/cafe.jpg",
        "params": {}
    },
    {
        "name": "exterior_villa",
        "prompt": "Transform this old facade into a modern luxury villa",
        "style": "luxury",
        "intent": "full_redesign",
        "image": "uploads/house_facade.jpg",
        "params": {}
    },
    {
        "name": "kitchen_redesign",
        "prompt": "Full redesign of this kitchen, add oak wood paneling",
        "style": "japandi",
        "intent": "full_redesign",
        "image": "uploads/kitchen.jpg",
        "params": {}
    },
    {
        "name": "bathroom_preservation",
        "prompt": "Repaint walls, but keep plumbing and bath",
        "style": "minimalist",
        "intent": "recolor_object",
        "image": "uploads/bathroom.jpg",
        "params": {"object_type": "walls"}
    },
    {
        "name": "conflict_styles",
        "prompt": "Redesign room mixing japandi style and industrial loft",
        "style": "loft",
        "intent": "full_redesign",
        "image": "uploads/loft_japandi.jpg",
        "params": {}
    },
    {
        "name": "impossible_geometry",
        "prompt": "Make the walls organic curved and add a circular floating bed",
        "style": "modern",
        "intent": "full_redesign",
        "image": "uploads/bedroom.jpg",
        "params": {}
    },
    {
        "name": "contradictory_instructions",
        "prompt": "Change style to scandinavian but do not touch walls or floor, change everything",
        "style": "scandinavian",
        "intent": "change_style",
        "image": "uploads/dining.jpg",
        "params": {}
    },
    {
        "name": "multilingual_mixed",
        "prompt": "Полный редизайн гостиной в стиле luxury classic, add velvet кушетку",
        "style": "luxury",
        "intent": "full_redesign",
        "image": "uploads/living_classic.jpg",
        "params": {}
    },
    {
        "name": "empty_room_completion",
        "prompt": "Furnish this empty concrete room with modern minimal furniture",
        "style": "minimalist",
        "intent": "full_redesign",
        "image": "uploads/empty_concrete.jpg",
        "params": {}
    }
]

def ensure_test_image(path: str):
    full_path = os.path.join("data", path)
    os.makedirs(os.path.dirname(full_path), exist_ok=True)
    if not os.path.exists(full_path):
        # Создаем фиктивное изображение
        img = Image.fromarray(np.random.randint(0, 255, (512, 512, 3), dtype=np.uint8))
        img.save(full_path)
    return path

async def main():
    config = get_config()
    # Принудительно ставим mock_mode = True для прогона без GPU, но с получением всех JSON рантайм-данных
    config.config_dict["app"]["mock_mode"] = True
    config.config_dict["database"]["url"] = "sqlite+aiosqlite:///./roomai_audit.db"

    # Инициализируем БД аудита
    from core.database.session import engine
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    # Инициализируем провайдеров
    from core.providers.registry import ProviderRegistry, ProviderType
    from providers.generation.local_basic_provider import LocalBasicProvider
    from providers.vision.sam_provider import SAMProvider
    from providers.vision.depth_provider import DepthProvider
    from providers.vision.style_provider import StyleProvider
    from providers.vision.segmentation_provider import SemanticSegmentationProvider
    from providers.vision.scene_classifier_provider import SceneClassifierProvider
    from providers.llm.ollama_provider import OllamaProvider

    registry = ProviderRegistry.get_instance()
    storage_root = "data"
    registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root=storage_root), is_default=True)
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    registry.register(ProviderType.VISION, "style", StyleProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())
    registry.register(ProviderType.LLM, "fallback", OllamaProvider(base_url="http://localhost:11434", model="mock"), is_default=True)

    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)

    audit_results = []

    print("Starting Runtime Validation of 10 Scenarios...")

    for i, sc in enumerate(SCENARIOS):
        print(f"\n[{i+1}/10] Running Scenario: '{sc['name']}'")
        rel_image = ensure_test_image(sc["image"])
        
        project_id = uuid.uuid4()
        task_id = uuid.uuid4()
        trace_id = f"audit-trace-{i+1}-{uuid.uuid4().hex[:6]}"

        # Ссылка на исходную картинку в проекте
        payload = GenerationRequest(
            project_id=project_id,
            intent=sc["intent"],
            style=sc["style"],
            prompt=sc["prompt"],
            image_path=rel_image,
            request_analysis=True,
            params=sc["params"]
        )

        task = TaskDTO(
            id=task_id,
            project_id=project_id,
            type=TaskType.GENERATE,
            trace_id=trace_id,
            payload=payload
        )

        async with AsyncSessionLocal() as session:
            session.add(DBProject(id=str(project_id), name=f"Audit Project {sc['name']}"))
            session.add(DBTask(
                id=str(task_id),
                project_id=str(project_id),
                status=task.status.value,
                payload=task.payload.model_dump(mode='json'),
                current_stage=task.current_stage.value,
                trace_id=task.trace_id
            ))
            await session.commit()

        # Выполняем пайплайн
        await executor.execute(task)

        # Вынимаем результат
        res = task.result
        intel = res.get("metadata", {}).get("intelligence", {})
        decision = intel.get("decision", {})

        scenario_dump = {
            "scenario": sc["name"],
            "user_input": {
                "prompt": sc["prompt"],
                "intent": sc["intent"],
                "style": sc["style"],
                "params": sc["params"]
            },
            "parsed_intents_json": intel,
            "scene_classifier_output": res.get("metadata", {}).get("scene_analysis", {}),
            "final_assembled_prompt": res.get("metadata", {}).get("enhanced_prompt", ""),
            "final_negative_prompt": res.get("metadata", {}).get("negative_prompt", ""),
            "routing_decision": {
                "intent": res.get("metadata", {}).get("intent", ""),
                "provider_name": decision.get("provider_name", "local_basic"),
            },
            "selected_model": decision.get("model", "Lykon/juggernaut-xl-v10"),
            "selected_controlnet": "diffusers/controlnet-depth-sdxl-1.0" if decision.get("preserve_geometry", True) else "None",
            "strength": decision.get("strength", 0.8),
            "mask_strategy": {
                "mask_path": res.get("metadata", {}).get("mask_path", "None"),
                "protected_mask_path": res.get("metadata", {}).get("protected_mask_path", "None"),
                "preserve_geometry": decision.get("preserve_geometry", True)
            }
        }
        audit_results.append(scenario_dump)

    # Сохраняем в JSON-файл аудита
    output_dir = "data/audit_dumps"
    os.makedirs(output_dir, exist_ok=True)
    output_file = os.path.join(output_dir, "runtime_validation.json")
    with open(output_file, "w", encoding="utf-8") as f:
        json.dump(audit_results, f, ensure_ascii=False, indent=2)

    print(f"\nSuccessfully generated audit logs. Saved to {output_file}")

if __name__ == "__main__":
    asyncio.run(main())
