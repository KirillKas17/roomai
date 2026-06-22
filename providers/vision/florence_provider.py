import os
import torch
import numpy as np
from PIL import Image
from typing import Any, Dict, List
from transformers import AutoProcessor, AutoModelForCausalLM

from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()

class FlorenceProvider(BaseVisionProvider):
    """
    Advanced Vision Provider using Microsoft Florence-2 for
    open-vocabulary object detection and scene description.
    """
    _instance = None

    def __init__(self):
        self.config = get_config()
        self.device = self.config.get("vision.device", "cuda" if torch.cuda.is_available() else "cpu")
        self.model_id = self.config.get("vision.florence_model", "microsoft/Florence-2-base")
        self.model = None
        self.processor = None
        self.torch_dtype = torch.float16 if self.device == "cuda" else torch.float32

    @classmethod
    def get_instance(cls):
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def _ensure_model_loaded(self):
        if self.model is None:
            import asyncio
            from core.generation.lifecycle_manager import ModelLifecycleManager

            # Request VRAM context
            ModelLifecycleManager.get_instance().prepare_for("vision_analysis")

            logger.info(f"Loading Florence-2 model: {self.model_id} on {self.device}")

            def _load():
                model = AutoModelForCausalLM.from_pretrained(
                    self.model_id,
                    trust_remote_code=True,
                    torch_dtype=self.torch_dtype,
                    attn_implementation="eager" if self.device == "cuda" else None
                ).to(self.device)
                processor = AutoProcessor.from_pretrained(self.model_id, trust_remote_code=True)
                return model, processor

            self.model, self.processor = await asyncio.to_thread(_load)
            logger.info("Florence-2 model loaded successfully.")

    async def detect_objects(self, image_path: str, query: str | None = None) -> List[Dict[str, Any]]:
        """
        Detects objects using Florence-2 <CAPTION_TO_PHRASE_GROUNDING>.
        """
        await self._ensure_model_loaded()

        if not query:
            query = "curtains, window, lamp, nightstand, bed, floor, ceiling, wall, socket, radiator, table, chair, sofa"

        logger.info(f"Florence-2 detecting: {query}")
        image = Image.open(image_path).convert("RGB")

        task_prompt = "<CAPTION_TO_PHRASE_GROUNDING>"
        inputs = self.processor(text=task_prompt + query, images=image, return_tensors="pt").to(self.device, self.torch_dtype)

        import asyncio
        def _generate():
            with torch.no_grad():
                generated_ids = self.model.generate(
                    input_ids=inputs["input_ids"],
                    pixel_values=inputs["pixel_values"],
                    max_new_tokens=1024,
                    num_beams=3,
                    do_sample=False,
                    use_cache=False
                )
            return generated_ids

        generated_ids = await asyncio.to_thread(_generate)

        generated_text = self.processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
        parsed_answer = self.processor.post_process_generation(
            generated_text,
            task=task_prompt,
            image_size=(image.width, image.height)
        )

        results = parsed_answer[task_prompt]
        detected = []
        for bbox, label in zip(results['bboxes'], results['labels']):
            detected.append({
                "label": label,
                "confidence": 0.95, # Florence grounding is usually high confidence
                "bbox": [float(v) for v in bbox]
            })

        return detected

    async def analyze_image(self, image_path: str, **kwargs: Any) -> Dict[str, Any]:
        """Detailed image captioning."""
        await self._ensure_model_loaded()
        image = Image.open(image_path).convert("RGB")
        task_prompt = "<DETAILED_CAPTION>"

        inputs = self.processor(text=task_prompt, images=image, return_tensors="pt").to(self.device, self.torch_dtype)

        import asyncio
        def _generate():
            with torch.no_grad():
                generated_ids = self.model.generate(
                    input_ids=inputs["input_ids"],
                    pixel_values=inputs["pixel_values"],
                    max_new_tokens=512,
                    num_beams=3,
                    use_cache=False
                )
            return generated_ids

        generated_ids = await asyncio.to_thread(_generate)
        caption = self.processor.batch_decode(generated_ids, skip_special_tokens=True)[0]
        return {"caption": caption}

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""

    def unload(self):
        if self.model is not None:
            logger.info("Unloading Florence-2 model...")
            self.model = None
            self.processor = None
            if self.device == "cuda":
                torch.cuda.empty_cache()
