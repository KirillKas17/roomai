import cv2
import numpy as np
import hashlib
import os
from PIL import Image
from typing import List, Tuple, Dict, Any
from core.logging.logger import get_logger

logger = get_logger()

# In-memory SVG path cache
_svg_path_cache: Dict[str, str] = {}


def get_mask_hash(mask_path_or_bytes: Any) -> str:
    """Generates an MD5 hash of the mask file or bytes for caching."""
    if isinstance(mask_path_or_bytes, bytes):
        return hashlib.md5(mask_path_or_bytes).hexdigest()
    elif isinstance(mask_path_or_bytes, str) and os.path.exists(mask_path_or_bytes):
        hasher = hashlib.md5()
        with open(mask_path_or_bytes, 'rb') as f:
            buf = f.read(65536)
            while len(buf) > 0:
                hasher.update(buf)
                buf = f.read(65536)
        return hasher.hexdigest()
    return str(mask_path_or_bytes)


def clean_mask(mask_arr: np.ndarray) -> np.ndarray:
    """
    Stage 1: Mask Cleanup.
    Applies morphological operations and removes small isolated components.
    """
    # Ensure binary mask
    binary = np.where(mask_arr > 127, 255, 0).astype(np.uint8)

    # Morphological opening & closing
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
    binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)

    # Connected components cleanup to remove isolated noise pixels (area < 150px)
    num_labels, labels, stats, centroids = cv2.connectedComponentsWithStats(binary)
    for i in range(1, num_labels):
        area = stats[i, cv2.CC_STAT_AREA]
        if area < 150:
            binary[labels == i] = 0

    return binary


def extract_smooth_svg_path(mask_path: str) -> str:
    """
    Full pipeline to convert a binary mask into a smoothed SVG path.
    With caching enabled.
    """
    if not mask_path or not os.path.exists(mask_path):
        return ""

    # Check cache
    cache_key = get_mask_hash(mask_path)
    if cache_key in _svg_path_cache:
        return _svg_path_cache[cache_key]

    try:
        # Load mask
        mask_img = Image.open(mask_path).convert('L')
        mask_arr = np.array(mask_img)

        # 1. Clean mask
        cleaned = clean_mask(mask_arr)

        # 2. Extract contour
        contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        if not contours:
            return ""

        # Select largest contour
        largest_contour = max(contours, key=cv2.contourArea)
        if cv2.contourArea(largest_contour) < 50:
            return ""

        # 3. Polygon Simplification (Adaptive Douglas-Peucker)
        perimeter = cv2.arcLength(largest_contour, True)
        # Adaptive epsilon: 0.0015 for more detail, was 0.0025
        epsilon = 0.0015 * perimeter
        approx = cv2.approxPolyDP(largest_contour, epsilon, True)

        # Reshape to list of [x, y] coordinates
        points = approx.reshape(-1, 2).tolist()

        # 4. Path Smoothing (Cubic Bezier Spline generation)
        # Tension 0.25 for slightly smoother curves
        svg_path = smooth_points_to_svg(points, tension=0.25)

        # Cache results
        _svg_path_cache[cache_key] = svg_path
        return svg_path

    except Exception as e:
        logger.error(f"Failed to extract SVG path from mask: {e}")
        return ""


def smooth_points_to_svg(points: List[List[float]], tension: float = 0.2) -> str:
    """
    Stage 4: Path Smoothing.
    Converts simplified polygon points into a smoothed SVG path with cubic bezier curves.
    """
    n = len(points)
    if n < 3:
        # Straight line segments if not enough points
        path_cmds = []
        for i, pt in enumerate(points):
            cmd = "M" if i == 0 else "L"
            path_cmds.append(f"{cmd} {pt[0]:.1f} {pt[1]:.1f}")
        if n > 0:
            path_cmds.append("Z")
        return " ".join(path_cmds)

    path_cmds = [f"M {points[0][0]:.1f} {points[0][1]:.1f}"]

    for i in range(n):
        p0 = points[i - 1]
        p1 = points[i]
        p2 = points[(i + 1) % n]
        p3 = points[(i + 2) % n]

        # Cubic Bezier control points calculation
        cp1_x = p1[0] + tension * (p2[0] - p0[0])
        cp1_y = p1[1] + tension * (p2[1] - p0[1])

        cp2_x = p2[0] - tension * (p3[0] - p1[0])
        cp2_y = p2[1] - tension * (p3[1] - p1[1])

        path_cmds.append(
            f"C {cp1_x:.1f} {cp1_y:.1f}, {cp2_x:.1f} {cp2_y:.1f}, {p2[0]:.1f} {p2[1]:.1f}"
        )

    path_cmds.append("Z")
    return " ".join(path_cmds)
