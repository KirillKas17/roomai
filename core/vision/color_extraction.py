from typing import Any, Dict, List, Optional, Tuple
from PIL import Image
import numpy as np

from core.logging.logger import get_logger

logger = get_logger()

def extract_room_color_profile(image_path: str) -> Dict[str, Any]:
    """
    Extract dominant colors from room image with sandbox protection and performance optimization.
    """
    try:
        from core.storage.asset_manager import AssetManager
        # Performance optimization: Resize to 128x128 for color analysis
        img = AssetManager.get_instance().load_image(image_path).convert("RGB").resize((128, 128), Image.NEAREST)
        img_arr = np.array(img)

        # Get overall dominant colors (top 5)
        pixels = img_arr.reshape(-1, 3)
        from collections import Counter
        color_counts = Counter(map(tuple, pixels))
        top_colors = color_counts.most_common(5)

        dominant_colors = []
        for rgb, count in top_colors:
            r, g, b = rgb
            hex_color = f"#{r:02x}{g:02x}{b:02x}"
            dominant_colors.append({
                "rgb": [int(r), int(g), int(b)],
                "hex": hex_color,
                "dominance": count / len(pixels)
            })

        # Simple surface color estimation based on thirds
        h, w = img_arr.shape[:2]
        top_third = img_arr[:h//3, :, :]
        mid_third = img_arr[h//3:2*h//3, :, :]
        bottom_third = img_arr[2*h//3:, :, :]

        def get_dominant_for_region(region_arr):
            pixels = region_arr.reshape(-1, 3)
            color_counts = Counter(map(tuple, pixels))
            top_rgb, _ = color_counts.most_common(1)[0]
            r, g, b = top_rgb
            return {
                "rgb": [int(r), int(g), int(b)],
                "hex": f"#{r:02x}{g:02x}{b:02x}"
            }

        return {
            "dominant_colors": dominant_colors,
            "surface_colors": {
                "wall": get_dominant_for_region(top_third),
                "floor": get_dominant_for_region(bottom_third),
                "furniture": get_dominant_for_region(mid_third)
            },
            "room_palette": [c["hex"] for c in dominant_colors[:3]]
        }
    except Exception as e:
        logger.error(f"Color extraction failed for {image_path}: {e}")
        return {
            "dominant_colors": [{"rgb": [255, 255, 255], "hex": "#ffffff", "dominance": 1.0}],
            "surface_colors": {
                "wall": {"rgb": [255, 255, 255], "hex": "#ffffff"},
                "floor": {"rgb": [128, 128, 128], "hex": "#808080"},
                "furniture": {"rgb": [200, 200, 200], "hex": "#c0c0c0"}
            },
            "room_palette": ["#ffffff", "#808080", "#c0c0c0"]
        }

def color_similarity(color1: str, color2: str) -> float:
    """Calculate similarity between two colors (0-1)."""
    try:
        def hex_to_rgb(hex_color):
            hex_color = hex_color.lstrip("#")
            return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))

        r1, g1, b1 = hex_to_rgb(color1)
        r2, g2, b2 = hex_to_rgb(color2)

        diff = np.sqrt((r1-r2)**2 + (g1-g2)**2 + (b1-b2)**2)
        return max(0.0, 1.0 - diff / 765.0)
    except Exception:
        return 0.5

def check_color_compatibility(product_color: str, room_palette: List[str], threshold: float = 0.3) -> bool:
    """Check if product color is compatible with room palette."""
    if not room_palette or not product_color:
        return True
    for room_color in room_palette:
        if color_similarity(product_color, room_color) > threshold:
            return True
    return False
