import os
from typing import Any
from PIL import Image
from core.logging.logger import get_logger
from core.config.loader import get_config
from core.generation.image_processing.mask_processor import MaskProcessor
from providers.vision.object_detection.yolo_provider import YOLOProvider
from providers.vision.sam_provider import SAMProvider

logger = get_logger()

class StructuralDetector:
    """
    Detects structural elements like windows, doors, walls, floors.
    Uses YOLO for detection and SAM for precise masking.
    """
    def __init__(self):
        self.config = get_config()
        self.yolo = YOLOProvider.get_instance()
        self.sam = SAMProvider()
        
        # Classes to protect. Standard COCO doesn't have windows, 
        # but custom models or ADE20k models do.
        # We also include things like 'sink' or 'refrigerator' as they are often fixed.
        self.structural_classes = self.config.get(
            "vision.structural_classes", 
            ["window", "door", "sink", "toilet", "radiator", "staircase"]
        )

    async def generate_structural_mask(self, image_path: str) -> str | None:
        """
        Detects structural elements and returns a combined mask path.
        """
        logger.info(f"Generating structural mask for {image_path}")
        
        # 1. Detect objects
        objects = await self.yolo.detect(image_path)
        
        # 2. Filter for structural elements
        elements = [obj for obj in objects if obj["label"] in self.structural_classes]
        
        if not elements:
            logger.info("No structural elements detected to protect.")
            return None
            
        logger.info(f"Found {len(elements)} structural elements. Generating precise masks...")
        
        mask_paths = []
        try:
            for i, obj in enumerate(elements):
                # Calculate center point of bbox for SAM
                x1, y1, x2, y2 = obj["bbox"]
                center_x = int((x1 + x2) / 2)
                center_y = int((y1 + y2) / 2)
                
                # Get precise mask via SAM
                mask_path = await self.sam.click_segmentation(
                    image_path, 
                    [{"x": center_x, "y": center_y, "label": 1}]
                )
                mask_paths.append(mask_path)
                
            if not mask_paths:
                return None
                
            # 3. Combine all masks
            combined_img = MaskProcessor.combine_masks(mask_paths, mode="union")
            if combined_img:
                storage_root = self.config.get("storage.root", "data")
                mask_dir = os.path.join(storage_root, "masks")
                res_path = MaskProcessor.save_mask(combined_img, mask_dir, prefix="structural")
                
                logger.info(f"Structural mask generated: {res_path}")
                return res_path
                
        except Exception as e:
            logger.error(f"Failed to generate structural mask: {e}")
            
        return None
