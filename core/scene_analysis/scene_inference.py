"""Эвристический анализ сцены по изображению и детекциям YOLO (без mock/random)."""

from __future__ import annotations

from typing import Any

import numpy as np
from PIL import Image

# COCO-метки YOLO → тип комнаты
ROOM_OBJECT_SIGNALS: dict[str, set[str]] = {
    "bedroom": {"bed", "person", "pillow", "nightstand"},
    "living_room": {"couch", "sofa", "tv", "remote", "potted plant", "vase", "curtain", "armchair"},
    "kitchen": {"refrigerator", "microwave", "oven", "sink", "bowl", "bottle", "cabinet"},
    "bathroom": {"toilet", "sink", "mirror"},
    "dining_room": {"dining table", "chair", "wine glass", "cup"},
    "office": {"laptop", "keyboard", "mouse", "book", "tv", "desk"},
}

INTERIOR_STYLES = [
    "modern",
    "minimal",
    "scandinavian",
    "loft",
    "industrial",
    "classic",
    "japandi",
    "boho",
    "luxury",
    "contemporary",
]

# Подсказки для zero-shot: цвет + насыщенность → стиль
STYLE_COLOR_HINTS: dict[str, dict[str, float]] = {
    "minimal": {"saturation_max": 0.28, "warmth_neutral": 0.15},
    "scandinavian": {"warmth_min": 0.52, "saturation_max": 0.45, "brightness_min": 0.45},
    "modern": {"saturation_mid": 0.35, "contrast_min": 0.12},
    "loft": {"contrast_min": 0.18, "saturation_max": 0.4},
    "industrial": {"warmth_max": 0.48, "contrast_min": 0.15},
    "luxury": {"contrast_min": 0.14, "warmth_min": 0.5},
    "japandi": {"warmth_min": 0.5, "saturation_max": 0.38},
    "boho": {"saturation_min": 0.35, "warmth_min": 0.55},
    "contemporary": {"brightness_min": 0.4},
    "classic": {"warmth_min": 0.58, "saturation_min": 0.25},
}


def _load_image_stats(image_path: str) -> dict[str, float]:
    img = Image.open(image_path).convert("RGB")
    img.thumbnail((512, 512))
    arr = np.asarray(img, dtype=np.float32) / 255.0
    r, g, b = arr[..., 0], arr[..., 1], arr[..., 2]
    brightness = float(np.mean(0.299 * r + 0.587 * g + 0.114 * b))
    warmth = float(np.mean(r) - np.mean(b))
    saturation = float(np.mean(np.max(arr, axis=-1) - np.min(arr, axis=-1)))
    contrast = float(np.std(0.299 * r + 0.587 * g + 0.114 * b))
    return {
        "brightness": brightness,
        "warmth": warmth,
        "saturation": saturation,
        "contrast": contrast,
    }


def _extract_palette_hex(image_path: str, k: int = 4) -> list[str]:
    img = Image.open(image_path).convert("RGB")
    img = img.resize((128, 128))
    pixels = np.asarray(img).reshape(-1, 3)
    # Простая квантизация через unique (быстро, без sklearn)
    sampled = pixels[:: max(1, len(pixels) // 2000)]
    quantized = (sampled // 32) * 32 + 16
    unique, counts = np.unique(quantized, axis=0, return_counts=True)
    top = unique[np.argsort(counts)[-k:][::-1]]
    return [f"#{int(c[0]):02x}{int(c[1]):02x}{int(c[2]):02x}" for c in top]


def infer_room_type(detected_labels: list[str]) -> tuple[str, float]:
    labels = {label.lower() for label in detected_labels}
    scores: dict[str, float] = {}
    for room, signals in ROOM_OBJECT_SIGNALS.items():
        overlap = labels & signals
        if overlap:
            scores[room] = scores.get(room, 0.0) + len(overlap) * 1.0
    if not scores:
        return "living_room", 0.35
    best = max(scores, key=scores.get)
    confidence = min(0.95, 0.4 + scores[best] * 0.15)
    return best, confidence


def infer_lighting(stats: dict[str, float]) -> tuple[str, float]:
    b, c = stats["brightness"], stats["contrast"]
    if b > 0.62 and c < 0.14:
        return "bright_natural", 0.75
    if b > 0.55:
        return "well_lit", 0.7
    if b < 0.35:
        return "moody_dim", 0.72
    if c > 0.18:
        return "dramatic_contrast", 0.68
    return "balanced", 0.65


def infer_style(stats: dict[str, float], room_type: str) -> tuple[str, float]:
    scores: dict[str, float] = {s: 0.1 for s in INTERIOR_STYLES}
    sat, warm, bright, contrast = (
        stats["saturation"],
        stats["warmth"],
        stats["brightness"],
        stats["contrast"],
    )

    if sat < 0.28:
        scores["minimal"] += 2.0
    if warm > 0.52 and sat < 0.45:
        scores["scandinavian"] += 1.8
        scores["japandi"] += 1.2
    if contrast > 0.16 and sat < 0.42:
        scores["loft"] += 1.5
        scores["industrial"] += 1.0
    if warm > 0.58 and sat > 0.3:
        scores["boho"] += 1.4
        scores["classic"] += 0.8
    if bright > 0.5 and 0.3 < sat < 0.5:
        scores["modern"] += 1.6
        scores["contemporary"] += 1.2
    if contrast > 0.14 and warm > 0.5:
        scores["luxury"] += 1.3

    if room_type == "kitchen":
        scores["modern"] += 0.5
    elif room_type == "bedroom":
        scores["scandinavian"] += 0.4

    best = max(scores, key=scores.get)
    total = sum(scores.values())
    confidence = min(0.92, scores[best] / total if total else 0.5)
    return best, round(confidence, 2)


def detect_finish_state(image_path: str) -> dict[str, Any]:
    """
    Analyzes the image to detect the room's renovation/finish state.
    Distinguishes 'empty_finished_room' (renovated but empty) from 'raw_unfinished_room' (bare concrete/brick).
    """
    stats = _load_image_stats(image_path)

    # Load grayscale image for local gradient analysis
    img = Image.open(image_path).convert("L")
    img.thumbnail((256, 256))
    arr = np.asarray(img, dtype=np.float32) / 255.0

    # Compute simple gradients
    dx = np.diff(arr, axis=1)
    dy = np.diff(arr, axis=0)

    gradient_std = float(np.std(dx) + np.std(dy))

    # Extract dominant colors
    colors = _extract_palette_hex(image_path, k=3)

    # Identify concrete (grey) or raw brick (terracotta) tones
    concrete_brick_signals = 0.0
    for color in colors:
        r = int(color[1:3], 16) / 255.0
        g = int(color[3:5], 16) / 255.0
        b = int(color[5:7], 16) / 255.0

        # Concrete: low saturation, mid brightness
        if abs(r - g) < 0.08 and abs(g - b) < 0.08 and 0.2 < r < 0.7:
            concrete_brick_signals += 1.0
        # Brick: reddish-brown
        elif r > 0.4 and g > 0.25 and b < 0.35 and r > b + 0.15:
            concrete_brick_signals += 1.5

    # Compute raw score (0.0 means completely raw, 1.0 means completely finished)
    raw_factor = 0.0
    if gradient_std > 0.12:
        raw_factor += 0.3
    if concrete_brick_signals >= 1.0:
        raw_factor += 0.4
    if stats["contrast"] > 0.18:
        raw_factor += 0.2

    finish_score = round(max(0.0, min(1.0, 1.0 - raw_factor)), 2)
    finish_state = "empty_finished_room" if finish_score > 0.60 else "raw_unfinished_room"

    return {
        "finish_score": finish_score,
        "finish_state": finish_state
    }


def build_scene_insights(
    image_path: str,
    detected_objects: list[dict[str, Any]],
) -> dict[str, Any]:
    stats = _load_image_stats(image_path)
    labels = [obj.get("label", "") for obj in detected_objects if obj.get("label")]
    room_type, room_conf = infer_room_type(labels)
    lighting, light_conf = infer_lighting(stats)
    style, style_conf = infer_style(stats, room_type)
    colors = _extract_palette_hex(image_path)
    colors_rgb = [[int(c[1:3], 16), int(c[3:5], 16), int(c[5:7], 16)] for c in colors]

    finish_info = detect_finish_state(image_path)

    insights = {
        "room_type": room_type,
        "room_confidence": room_conf,
        "lighting": lighting,
        "lighting_confidence": light_conf,
        "style": style,
        "style_confidence": style_conf,
        "dominant_colors": colors,
        "dominant_colors_rgb": colors_rgb,
        "image_stats": stats,
    }
    insights.update(finish_info)
    return insights

