from __future__ import annotations

from dataclasses import dataclass
import os
import tempfile
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import numpy as np
from PIL import Image


VISUAL_PRIORITY_WEIGHTS = {
    "vector_similarity": 0.75,
    "attribute_match": 0.20,
    "price_alignment": 0.05,
}


def load_image(image_input: Any) -> Optional[Image.Image]:
    if image_input is None:
        return None
    if isinstance(image_input, Image.Image):
        return image_input
    if isinstance(image_input, str):
        if image_input.startswith("data:image"):
            try:
                import base64
                import io
                _, encoded = image_input.split(",", 1)
                return Image.open(io.BytesIO(base64.b64decode(encoded)))
            except Exception:
                return None
        if os.path.exists(image_input):
            try:
                return Image.open(image_input)
            except Exception:
                return None
        return None
    if isinstance(image_input, bytes):
        try:
            import io
            return Image.open(io.BytesIO(image_input))
        except Exception:
            return None
    return None


def normalize_attribute(name: str, value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    val = str(value).strip().lower()
    if name == "color":
        if val in ["beige", "light beige", "sand", "cream", "ivory", "wheat"]:
            return "beige"
        if val in ["white", "snow", "off-white"]:
            return "white"
        if val in ["black", "charcoal", "dark grey", "onyx"]:
            return "black"
        if val in ["grey", "gray", "silver"]:
            return "grey"
        if val in ["brown", "chocolate", "espresso", "taupe"]:
            return "brown"
    elif name == "material":
        if val in ["fabric", "textile", "soft upholstery", "boucle", "velvet", "chenille", "linen", "cotton", "polyester"]:
            return "fabric"
        if val in ["wood", "wooden", "oak", "walnut", "pine", "timber"]:
            return "wood"
        if val in ["metal", "steel", "iron", "aluminum", "brass", "chrome", "bronze"]:
            return "metal"
        if val in ["leather", "faux leather", "eco-leather", "suede"]:
            return "leather"
        if val in ["glass", "tempered glass"]:
            return "glass"
    return val


@dataclass(frozen=True)
class AttributeMatchResult:
    score: float
    reasons: List[str]
    shape_passed: bool


def normalize_embedding(vector: Sequence[float]) -> List[float]:
    arr = np.asarray(vector, dtype=np.float32)
    if arr.size == 0:
        return []
    norm = float(np.linalg.norm(arr))
    if norm <= 1e-12:
        return [0.0] * arr.size
    return (arr / norm).astype(np.float32).tolist()


def cosine_similarity(v1: Sequence[float], v2: Sequence[float]) -> float:
    if not v1 or not v2:
        return 0.0
    a = np.asarray(v1, dtype=np.float32)
    b = np.asarray(v2, dtype=np.float32)
    if a.shape != b.shape:
        return 0.0
    norm_a = float(np.linalg.norm(a))
    norm_b = float(np.linalg.norm(b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return float(np.dot(a, b) / (norm_a * norm_b))


def average_embeddings(vectors: Iterable[Sequence[float]]) -> List[float]:
    clean = [np.asarray(v, dtype=np.float32) for v in vectors if v]
    if not clean:
        return []
    if any(v.shape != clean[0].shape for v in clean):
        return []
    return normalize_embedding(np.mean(np.vstack(clean), axis=0).tolist())


def expand_bbox(
    bbox: Sequence[float],
    image_size: Tuple[int, int],
    scale: float = 1.1
) -> Optional[Tuple[int, int, int, int]]:
    width, height = image_size
    x1, y1, x2, y2 = [float(v) for v in bbox]
    if max(x1, y1, x2, y2) <= 1.0:
        x1, x2 = x1 * width, x2 * width
        y1, y2 = y1 * height, y2 * height

    if x2 <= x1 or y2 <= y1:
        return None

    cx = (x1 + x2) / 2.0
    cy = (y1 + y2) / 2.0
    box_w = x2 - x1
    box_h = y2 - y1
    scaled_w = box_w * scale
    scaled_h = box_h * scale

    return (
        max(0, int(cx - scaled_w / 2.0)),
        max(0, int(cy - scaled_h / 2.0)),
        min(width, int(cx + scaled_w / 2.0)),
        min(height, int(cy + scaled_h / 2.0)),
    )


def _save_image_to_temp_path(image: Image.Image) -> str:
    fd, path = tempfile.mkstemp(prefix="roomai_clip_crop_", suffix=".png")
    os.close(fd)
    image.save(path, format="PNG")
    return path


async def _refine_with_sam(
    image_input: Any,
    crop_box: Tuple[int, int, int, int],
    sam_provider: Optional[Any] = None
) -> Optional[str]:
    img = load_image(image_input)
    if img is None or sam_provider is None or not hasattr(sam_provider, "click_segmentation"):
        return None

    cx = int((crop_box[0] + crop_box[2]) / 2)
    cy = int((crop_box[1] + crop_box[3]) / 2)
    temp_path = None

    try:
        if isinstance(image_input, Image.Image) or isinstance(image_input, bytes) or (isinstance(image_input, str) and image_input.startswith("data:image")):
            temp_path = _save_image_to_temp_path(img)
            source_path = temp_path
        elif isinstance(image_input, str):
            source_path = image_input
        else:
            return None

        return await sam_provider.click_segmentation(
            source_path,
            [{"x": cx, "y": cy, "label": 1}]
        )
    except Exception:
        return None
    finally:
        if temp_path:
            try:
                os.unlink(temp_path)
            except OSError:
                pass


def apply_background_removal(
    image_input: Any,
    mask_input: Any
) -> Optional[Image.Image]:
    image = load_image(image_input)
    mask = load_image(mask_input)
    if image is None or mask is None:
        return image

    mask = mask.convert("L")
    if mask.getbbox() is None:
        return image
    if mask.size != image.size:
        mask = mask.resize(image.size, Image.Resampling.NEAREST)

    white = Image.new("RGB", image.size, (255, 255, 255))
    rgba = image.convert("RGBA")
    white.paste(rgba, mask=mask)
    return white.convert("RGB")


def crop_object_from_image(
    image_input: Any,
    bbox: Optional[Sequence[float]],
    image_size: Optional[Tuple[int, int]] = None,
    padding: float = 0.08,
    scale: float = 1.1,
    sam_provider: Optional[Any] = None
) -> Optional[Image.Image]:
    """
    Crop an object from a scene image using YOLO/SAM bbox coordinates.

    bbox can be normalized [x1, y1, x2, y2] in [0, 1] or pixel coordinates.
    image_size is required to distinguish normalized bboxes when max(bbox) <= 1.
    """
    img = load_image(image_input)
    if img is None:
        return None
    if not bbox or len(bbox) != 4:
        return img.convert("RGB")

    width, height = image_size or img.size
    crop_box = expand_bbox(bbox, (width, height), scale=scale)
    if crop_box is None:
        return None

    crop = img.crop(crop_box).convert("RGB")
    if sam_provider is None:
        return crop

    return crop


async def crop_object_from_image_async(
    image_input: Any,
    bbox: Optional[Sequence[float]],
    image_size: Optional[Tuple[int, int]] = None,
    scale: float = 1.1,
    sam_provider: Optional[Any] = None,
    use_sam: bool = True
) -> Optional[Image.Image]:
    img = load_image(image_input)
    if img is None:
        return None
    if not bbox or len(bbox) != 4:
        return img.convert("RGB")

    width, height = image_size or img.size
    crop_box = expand_bbox(bbox, (width, height), scale=scale)
    if crop_box is None:
        return None

    crop = img.crop(crop_box).convert("RGB")
    if not use_sam or sam_provider is None:
        return crop

    mask_path = await _refine_with_sam(image_input, crop_box, sam_provider)
    if mask_path is None:
        return crop

    return apply_background_removal(crop, mask_path)


def hard_shape_filter(scene_shape: Optional[Dict[str, Any]], product_shape: Optional[Dict[str, Any]]) -> bool:
    scene_shape = scene_shape or {}
    product_shape = product_shape or {}
    if scene_shape.get("armrest") != product_shape.get("armrest"):
        return False
    if scene_shape.get("legs") != product_shape.get("legs"):
        return False
    if scene_shape.get("backrest") != product_shape.get("backrest"):
        return False
    return True


def visual_consistency_filter(scene_shape: Optional[Dict[str, Any]], prod_shape: Optional[Dict[str, Any]]) -> bool:
    """
    Hard visual consistency filter for high-signal shape attributes.

    Missing attributes are treated as unknown and do not reject the candidate.
    """
    if not scene_shape or not prod_shape:
        return True

    for key in ("armrest", "legs", "backrest"):
        scene_value = scene_shape.get(key)
        prod_value = prod_shape.get(key)
        if scene_value and prod_value and str(scene_value).lower() != str(prod_value).lower():
            return False

    return True


def shape_match_score(scene_shape: Optional[Dict[str, Any]], prod_shape: Optional[Dict[str, Any]]) -> Tuple[float, List[str]]:
    if not scene_shape or not prod_shape:
        return 1.0, ["shape_unknown"]

    keys = ("armrest", "legs", "backrest", "cushions")
    scores = []
    reasons = []
    for key in keys:
        scene_value = scene_shape.get(key)
        prod_value = prod_shape.get(key)
        if not scene_value or not prod_value:
            continue
        matched = str(scene_value).lower() == str(prod_value).lower()
        scores.append(1.0 if matched else 0.0)
        if matched:
            reasons.append(f"{key}_match")
        else:
            reasons.append(f"{key}_mismatch")

    return (sum(scores) / len(scores)) if scores else 1.0, reasons


def _first_present(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, list):
        return value[0] if value else None
    return str(value)


def structured_attribute_match_score(
    product_attrs: Dict[str, Any],
    scene_attrs: Dict[str, Any]
) -> AttributeMatchResult:
    score = 0.0
    count = 0
    reasons: List[str] = []

    target_color = normalize_attribute("color", scene_attrs.get("color"))
    if target_color:
        count += 1
        prod_color = normalize_attribute("color", _first_present(product_attrs.get("color")))
        if prod_color == target_color:
            score += 1.0
            reasons.append("color_match")
        elif prod_color is None:
            score += 0.5
            reasons.append("color_unknown")

    target_material = normalize_attribute("material", _first_present(scene_attrs.get("material")))
    if target_material:
        count += 1
        prod_materials = product_attrs.get("material", [])
        if isinstance(prod_materials, str):
            prod_materials = [prod_materials]
        prod_material = normalize_attribute("material", _first_present(prod_materials))
        if prod_material == target_material:
            score += 1.0
            reasons.append("material_match")
        elif prod_material is None:
            score += 0.5
            reasons.append("material_unknown")

    target_style = scene_attrs.get("style") or scene_attrs.get("style_hint")
    if target_style:
        count += 1
        prod_style = product_attrs.get("style") or product_attrs.get("style_hint")
        if prod_style and str(target_style).lower() in str(prod_style).lower():
            score += 1.0
            reasons.append("style_match")
        elif prod_style is None:
            score += 0.5
            reasons.append("style_unknown")

    shape_score, shape_reasons = shape_match_score(scene_attrs.get("shape"), product_attrs.get("shape"))
    if shape_reasons and shape_reasons != ["shape_unknown"]:
        count += 1
        score += shape_score
        reasons.extend(shape_reasons)

    if count == 0:
        return AttributeMatchResult(score=1.0, reasons=["attribute_unknown"], shape_passed=True)

    return AttributeMatchResult(
        score=float(score / count),
        reasons=reasons,
        shape_passed=hard_shape_filter(scene_attrs.get("shape"), product_attrs.get("shape"))
    )


def compute_price_score(price: float, target_price: Optional[float] = None) -> float:
    if target_price is None or target_price <= 0:
        return 1.0
    diff = abs(float(price) - float(target_price))
    return float(max(0.0, 1.0 - (diff / float(target_price))))


def hybrid_match_score(
    vector_similarity: float,
    attribute_score: float,
    price_score: float,
    weights: Optional[Dict[str, float]] = None
) -> float:
    vector_similarity = max(0.0, min(1.0, float(vector_similarity or 0.0)))
    attribute_score = max(0.0, min(1.0, float(attribute_score or 0.0)))
    price_score = max(0.0, min(1.0, float(price_score or 0.0)))

    w = weights or VISUAL_PRIORITY_WEIGHTS

    return float(
        w.get("vector_similarity", 0.75) * vector_similarity +
        w.get("attribute_match", 0.20) * attribute_score +
        w.get("price_alignment", 0.05) * price_score
    )


def build_scene_attributes(scene_object: Any) -> Dict[str, Any]:
    if isinstance(scene_object, dict):
        return {
            "category": scene_object.get("type") or scene_object.get("category") or "object",
            "color": scene_object.get("color"),
            "material": scene_object.get("material"),
            "style": scene_object.get("style") or scene_object.get("style_hint"),
            "shape": scene_object.get("shape") or {},
            "dimensions": scene_object.get("dimensions") or {},
        }

    return {
        "category": getattr(scene_object, "type", getattr(scene_object, "category", "object")),
        "color": getattr(scene_object, "color", None),
        "material": getattr(scene_object, "material", None),
        "style": getattr(scene_object, "style", getattr(scene_object, "style_hint", None)),
        "shape": getattr(scene_object, "shape", {}) or {},
        "dimensions": getattr(scene_object, "dimensions", {}) or {},
    }
