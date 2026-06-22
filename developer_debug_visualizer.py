import os
from PIL import Image, ImageDraw, ImageFont

from core.logging.logger import get_logger

logger = get_logger()


class DeveloperDebugVisualizer:
    """
    Renders visual debug overlays: YOLO boxes, SAM masks, SegFormer masks,
    protected regions, scene graph walking paths, and critic score heatmaps.
    """

    def visualize(
        self,
        image_path: str,
        scene_graph: dict,
        reflection_analysis: dict,
        layout_analysis: dict,
        style_plan: dict,
        critic_results: dict,
        output_path: str
    ) -> str:
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Source image not found: {image_path}")

        logger.info(f"Generating developer debug visualizer overlay for {image_path}...")
        
        # Загружаем базовую картинку
        img = Image.open(image_path).convert("RGBA")
        width, height = img.size
        
        # Создаем прозрачный слой для наложений (overlay)
        overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        
        # 1. Отрисовка YOLO боксов и масок SegFormer/SAM
        objects = scene_graph.get("objects", [])
        for obj in objects:
            label = obj.get("label", "unknown")
            bbox = obj.get("bbox", [0, 0, 0, 0])
            confidence = obj.get("confidence", 0.0)
            
            # Денормализуем координаты bbox
            x1, y1, x2, y2 = bbox
            px1, py1 = int(x1 * width), int(y1 * height)
            px2, py2 = int(x2 * width), int(y2 * height)
            
            # Рисуем рамку YOLO
            color = (255, 0, 0, 160)  # Красный для мебели
            if label in ("window", "door", "doorway"):
                color = (0, 255, 255, 160)  # Голубой для проемов
            
            draw.rectangle([px1, py1, px2, py2], outline=color, width=3)
            
            # Текст с лейблом
            text = f"{label} ({confidence:.2f})"
            draw.text((px1 + 5, py1 + 5), text, fill=(255, 255, 255, 255))

        # 2. Отрисовка путей движения (Walking Paths)
        walking_paths = scene_graph.get("walking_paths", [])
        for path in walking_paths:
            if len(path) >= 2:
                points = [(int(p[0] * width), int(p[1] * height)) for p in path]
                # Рисуем пунктирную или толстую зеленую линию
                draw.line(points, fill=(0, 255, 0, 180), width=5)
                # Рисуем конечные точки
                for p in points:
                    draw.ellipse([p[0]-6, p[1]-6, p[0]+6, p[1]+6], fill=(0, 180, 0, 255))

        # 3. Отметка фокусных точек (Focal points)
        focal_points = scene_graph.get("focal_points", [])
        for fp in focal_points:
            # Отрисовываем отметку в центре изображения или на объекте
            if fp == "room_center":
                cx, cy = int(width * 0.5), int(height * 0.5)
                draw.ellipse([cx-15, cy-15, cx+15, cy+15], outline=(255, 165, 0, 220), width=4)
                draw.text((cx - 30, cy + 20), "Focal Point: Room Center", fill=(255, 165, 0, 255))

        # 4. Наложение тепловой карты критиков и оценок
        # Отрисуем панель дебага в левом верхнем углу
        panel_w, panel_h = 320, 220
        draw.rectangle([10, 10, panel_w, panel_h], fill=(0, 0, 0, 190), outline=(255, 255, 255, 100), width=2)
        
        draw.text((20, 20), "=== ARCHITECTURAL CRITICS ===", fill=(0, 255, 255, 255))
        
        y_offset = 50
        for critic_name, score in critic_results.items():
            # Зеленый для хорошего скора, красный для плохого
            text_color = (0, 255, 0, 255) if score >= 0.72 else (255, 50, 50, 255)
            draw.text((20, y_offset), f"{critic_name.capitalize()} Score: {score:.2f}", fill=text_color)
            y_offset += 25
            
        # Общий скор
        final_score = sum(critic_results.values()) / len(critic_results) if critic_results else 1.0
        final_color = (0, 255, 0, 255) if final_score >= 0.72 else (255, 50, 50, 255)
        draw.text((20, y_offset + 10), f"AGGREGATED SCORE: {final_score:.2f}", fill=final_color)

        # 5. Отражения и консервативный режим
        if reflection_analysis.get("has_reflection_hazard", False):
            draw.rectangle([10, height - 80, 400, height - 10], fill=(255, 0, 0, 80))
            draw.text((20, height - 70), "WARNING: Reflection hazards detected!", fill=(255, 255, 255, 255))
            draw.text((20, height - 45), f"Conservative Mode: ON | Strength Cap: {reflection_analysis.get('suggested_strength_cap'):.2f}", fill=(255, 255, 255, 255))

        # Совмещаем слои
        combined = Image.alpha_composite(img, overlay)
        
        # Сохраняем результат
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        combined.convert("RGB").save(output_path)
        logger.info(f"Visual debug layers saved to {output_path}")
        return output_path
