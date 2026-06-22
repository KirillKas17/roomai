import asyncio
import os
import uuid

import numpy as np
from PIL import Image

from api.dto.models import EditMode, GenerationRequest, TaskDTO, TaskType
from core.events.dispatcher import EventDispatcher
from core.pipeline.executor import PipelineExecutor


async def ai_selftest():
    print("--- AI Stack Selftest ---")
    
    # 1. Create mock project/task
    project_id = uuid.uuid4()
    
    # Create a dummy image
    test_img_path = "test_assets/selftest_input.png"
    os.makedirs("test_assets", exist_ok=True)
    if not os.path.exists(test_img_path):
        Image.new("RGB", (512, 512), (128, 128, 128)).save(test_img_path)
    
    # Create a dummy mask
    test_mask_path = "test_assets/selftest_mask.png"
    if not os.path.exists(test_mask_path):
        mask_data = np.zeros((512, 512), dtype=np.uint8)
        mask_data[200:300, 200:300] = 255
        Image.fromarray(mask_data).save(test_mask_path)

    request = GenerationRequest(
        project_id=project_id,
        prompt="selftest simple inpaint",
        image_path=test_img_path,
        mask_path=test_mask_path,
        edit_mode=EditMode.REPLACE,
        preserve_geometry=False,
        request_analysis=False
    )
    
    task = TaskDTO(
        id=uuid.uuid4(),
        project_id=project_id,
        type=TaskType.EDIT,
        payload=request,
        trace_id=f"selftest-{uuid.uuid4().hex[:8]}"
    )

    # 2. Run Pipeline Executor
    dispatcher = EventDispatcher()
    executor = PipelineExecutor(dispatcher)
    
    print("Running test inpaint task...")
    try:
        await executor.execute(task)
        
        if task.status == "completed":
            print(f"Inpaint success: {task.result['image_url']}")
            print("ROOMAI AI STACK VALIDATED")
        else:
            print(f"FAILED: {task.error}")
    except Exception as e:
        print(f"CRITICAL ERROR during selftest: {e}")

if __name__ == "__main__":
    asyncio.run(ai_selftest())
