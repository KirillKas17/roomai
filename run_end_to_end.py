import asyncio
import os
import json
import uuid
from PIL import Image
import numpy as np

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except:
    pass

import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.config.loader import get_config
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor
from core.providers.registry import ProviderRegistry, ProviderType
from api.dto.models import GenerationRequest, TaskDTO, TaskStatus, TaskType
from providers.generation.horde_provider import AIHordeProvider
from providers.generation.local_basic_provider import LocalBasicProvider
from providers.vision.sam_provider import SAMProvider
from providers.vision.segmentation_provider import SemanticSegmentationProvider
from providers.vision.depth_provider import DepthProvider

async def main():
    config = get_config()
    
    # Registration matching main.py
    registry = ProviderRegistry.get_instance()
    registry.register(ProviderType.GENERATION, "horde", AIHordeProvider())
    registry.register(ProviderType.GENERATION, "local_basic", LocalBasicProvider(storage_root="data"))
    registry.register(ProviderType.VISION, "sam", SAMProvider())
    registry.register(ProviderType.VISION, "segmentation", SemanticSegmentationProvider())
    registry.register(ProviderType.VISION, "depth", DepthProvider())
    
    # Create test room image
    audit_dir = 'audit_artifacts'
    os.makedirs(audit_dir, exist_ok=True)
    
    room_img = np.zeros((512, 512, 3), dtype=np.uint8)
    # Floor
    room_img[342:512, :, :] = [200, 190, 180]
    # Walls
    room_img[170:342, :, :] = [220, 215, 210]
    # Ceiling
    room_img[:170, :, :] = [230, 230, 230]
    # Sofa
    room_img[350:450, 50:200, 0] = 100
    room_img[350:450, 50:200, 1] = 80
    
    input_path = os.path.join(audit_dir, '01_input_image.png')
    Image.fromarray(room_img).save(input_path)
    
    # Create task
    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)
    
    project_id = uuid.uuid4()
    task_id = uuid.uuid4()
    trace_id = f"audit-{uuid.uuid4().hex[:8]}"
    
    payload = GenerationRequest(
        project_id=project_id,
        intent="full_redesign",
        style="scandinavian",
        image_path="uploads/01_input_image.png",  # Use uploads path for asset_manager
        request_analysis=True,
        params={"steps": 10, "resolution": 512}
    )
    
    # Also save to uploads path
    os.makedirs('data/uploads', exist_ok=True)
    Image.fromarray(room_img).save('data/uploads/01_input_image.png')
    
    task = TaskDTO(
        id=task_id,
        project_id=project_id,
        type=TaskType.GENERATE,
        trace_id=trace_id,
        payload=payload
    )
    
    print('=== RUNNING FULL PIPELINE ===')
    print(f'Image: data/uploads/01_input_image.png')
    print(f'Intent: full_redesign')
    print(f'Style: scandinavian')
    print(f'Trace: {trace_id}')
    print(f'\nConfig: mock_mode={config.get("app.mock_mode")}, allow_local={config.get("generation.allow_local_generation")}')
    
    # Execute
    try:
        await executor.execute(task)
        print(f'\nTask status: {task.status}')
        print(f'Task image_url: {task.result.get("image_url")}')
        
        # Save metadata
        with open(os.path.join(audit_dir, '08_generation_request.json'), 'w') as f:
            json.dump({
                'intent': task.payload.intent,
                'style': task.payload.style,
                'prompt': task.payload.prompt,
                'params': task.payload.params,
                'trace_id': task.trace_id
            }, f, indent=2)
        
        with open(os.path.join(audit_dir, '09_task_result.json'), 'w') as f:
            json.dump(task.result, f, indent=2, default=str)
            
    except Exception as e:
        print(f'ERROR: {e}')
        import traceback
        traceback.print_exc()

asyncio.run(main())