import os
import base64
import json
import httpx
from typing import Any, Dict, List
from core.config.loader import get_config
from core.logging.logger import get_logger
from providers.vision.base import BaseVisionProvider

logger = get_logger()

class GeminiVisionProvider(BaseVisionProvider):
    """
    Production-grade Vision Provider using Gemini 1.5 Flash via OpenRouter.
    Handles semantic scene understanding and occlusion-aware detection.
    """
    def __init__(self):
        self.config = get_config()
        self.api_key = os.getenv("OPENROUTER_API_KEY")
        self.api_url = "https://openrouter.ai/api/v1/chat/completions"
        # model identifier for OpenRouter
        self.model = self.config.get("vision.gemini_model", "google/gemini-2.0-flash-exp:free")

    async def detect_objects(self, image_path: str) -> List[Dict[str, Any]]:
        if not self.api_key:
            logger.error("GeminiVisionProvider: OPENROUTER_API_KEY not found")
            return []

        with open(image_path, "rb") as f:
            base64_image = base64.b64encode(f.read()).decode("utf-8")

        prompt = (
            "Task: Act as an expert interior architect. Analyze the image for a redesign app.\n"
            "Identify ALL objects including curtains (each panel separately), windows, furniture, and lighting.\n"
            "CRITICAL: Identify each wall surface separately (e.g., 'wall_left', 'wall_main').\n"
            "CRITICAL: For structural elements like walls and floors, provide bounding boxes that cover the ENTIRE surface, "
            "even if partially blocked by small decor items like flowers, vases, or diffusers. "
            "The boxes should represent the full logical extent of the wall behind occlusions.\n"
            "Return ONLY a valid JSON object in this format:\n"
            "{\"detections\": [{\"label\": \"string\", \"bbox\": [ymin, xmin, ymax, xmax]}]}\n"
            "Coordinates are normalized 0-1000."
        )

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.api_url,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    json={
                        "model": self.model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                                ]
                            }
                        ],
                        "response_format": {"type": "json_object"}
                    }
                )
                response.raise_for_status()
                result = response.json()
                content = result['choices'][0]['message']['content']
                data = json.loads(content)

                detections = []
                for det in data.get("detections", []):
                    detections.append({
                        "label": det["label"],
                        "confidence": 0.99,
                        "bbox": det["bbox"] # [ymin, xmin, ymax, xmax]
                    })
                return detections
        except Exception as e:
            logger.error(f"Gemini Vision API failed: {e}")
            return []

    async def analyze_image(self, image_path: str, **kwargs: Any) -> Dict[str, Any]:
        """
        Deep design reasoning using Gemini 1.5.
        Analyzes style, layout, materials, and gives architectural advice.
        """
        if not self.api_key:
            return {"error": "API Key missing"}

        with open(image_path, "rb") as f:
            base64_image = base64.b64encode(f.read()).decode("utf-8")

        prompt = (
            "Task: Act as a senior interior designer. Analyze this room.\n"
            "1. Identify the current dominant style.\n"
            "2. Identify materials (floor, walls, furniture).\n"
            "3. Identify lighting conditions.\n"
            "4. Suggest 3 specific redesign steps that would maintain structural integrity but elevate the aesthetic.\n"
            "Return ONLY a JSON object with these keys: "
            "{\"current_style\": \"\", \"materials\": [], \"lighting\": \"\", \"suggestions\": []}"
        )

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                response = await client.post(
                    self.api_url,
                    headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
                    json={
                        "model": self.model,
                        "messages": [
                            {
                                "role": "user",
                                "content": [
                                    {"type": "text", "text": prompt},
                                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}}
                                ]
                            }
                        ],
                        "response_format": {"type": "json_object"}
                    }
                )
                response.raise_for_status()
                result = response.json()
                return json.loads(result['choices'][0]['message']['content'])
        except Exception as e:
            logger.error(f"Gemini analysis failed: {e}")
            return {"error": str(e)}

    async def remove_background(self, image_path: str, **kwargs: Any) -> str:
        return ""
