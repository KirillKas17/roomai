from typing import Any
from core.scene_analysis.analyzer import SceneAnalyzer
from core.logging.logger import get_logger

logger = get_logger()


class ReferenceAnalyzer:
    def __init__(self):
        self.analyzer = SceneAnalyzer()

    async def analyze_reference(self, image_path: str) -> dict[str, Any]:
        """
        Analyze a user-provided reference image to extract aesthetic and design tags.
        """
        logger.info(f"Analyzing reference image at: {image_path}")
        try:
            analysis = await self.analyzer.analyze_scene(image_path)
            
            style = analysis.style if analysis.style != "unknown" else "modern"
            colors = ", ".join(analysis.dominant_colors[:3]) if analysis.dominant_colors else "harmonious colors"
            lighting = analysis.lighting_type if analysis.lighting_type != "unknown" else "natural lighting"
            
            # Infer material descriptions based on style category
            materials = "high quality materials"
            if style == "scandinavian":
                materials = "light oak wood, neutral textiles, wool"
            elif style == "japandi":
                materials = "warm bamboo, matte ceramics, organic linen"
            elif style == "loft":
                materials = "weathered red brick, exposed steel beams, raw concrete"
            elif style == "luxury":
                materials = "polished marble, soft velvet upholstery, gold accents"
            elif style == "minimal":
                materials = "brushed metal, polished concrete, clean glass"
            elif style == "warm_modern":
                materials = "teak wood, travertine stone, bouclé fabrics"

            # Create enhanced style keyword segment for prompt builder
            keywords = f"{style} style, palette of {colors}, materials like {materials}, {lighting}"
            
            logger.info(f"Reference analysis success. Extracted keywords: {keywords}")
            return {
                "style": style,
                "colors": analysis.dominant_colors,
                "lighting": lighting,
                "materials": materials,
                "aesthetic_keywords": keywords
            }
        except Exception as e:
            logger.error(f"Failed to analyze reference image: {e}")
            return {
                "style": "modern",
                "colors": [],
                "lighting": "natural lighting",
                "materials": "high quality materials",
                "aesthetic_keywords": "modern style, premium interior design"
            }
