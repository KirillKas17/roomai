import asyncio
import os
import sys
import torch
import numpy as np
from PIL import Image, ImageDraw

# Добавляем корневую папку проекта в sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from providers.vision.sam_provider import SAMProvider
from core.vision.contours import extract_smooth_svg_path

async def generate_masks_from_gemini(image_path: str, gemini_json: dict):
    print(f"--- Генерация ПРЕМИУМ масок на основе данных Gemini для: {image_path} ---")

    # Инициализация SAM2
    sam = SAMProvider()

    image = Image.open(image_path).convert("RGB")
    width, height = image.size

    overlay = Image.new('RGBA', image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    detections = gemini_json.get("detections", [])
    print(f"Обработка {len(detections)} объектов...")

    for i, det in enumerate(detections):
        label = det["label"]
        # Gemini format: [ymin, xmin, ymax, xmax] (normalized 0-1000)
        ymin, xmin, ymax, xmax = det["bbox"]

        # Пересчет в пиксели
        x1 = xmin * width / 1000
        y1 = ymin * height / 1000
        x2 = xmax * width / 1000
        y2 = ymax * height / 1000

        pixel_box = [x1, y1, x2, y2]

        print(f" [%] Сегментация {label} (SAM2)...")
        try:
            # Запускаем SAM2 по боксу от Gemini
            mask_path = await sam.click_segmentation(image_path, box=pixel_box)

            if mask_path and os.path.exists(mask_path):
                mask_img = Image.open(mask_path).convert('L')
                mask_arr = np.array(mask_img)

                # Рандомный цвет для каждого типа объекта
                import random
                color = (random.randint(50, 200), random.randint(50, 200), 255, 120)

                mask_indices = np.where(mask_arr > 127)
                # Рисуем маску на оверлее
                for y, x in zip(mask_indices[0], mask_indices[1]):
                    overlay.putpixel((x, y), color)

                # Рисуем подпись
                draw.text((x1 + 5, y1 + 5), label, fill=(255, 255, 255, 255))
        except Exception as e:
            print(f" [!] Ошибка для {label}: {e}")

    # Совмещаем результат
    final_output = Image.alpha_composite(image.convert('RGBA'), overlay)
    output_path = "data/gemini_to_sam_premium.png"
    os.makedirs("data", exist_ok=True)
    final_output.save(output_path)

    print(f"\n--- ГОТОВО! ---")
    print(f"Итоговая картинка с высококачественными масками: {output_path}")

if __name__ == "__main__":
    image_path = "data/system/uploads/uploads_28228b40.jpg"

    # Данные, которые предоставил пользователь
    gemini_data = {
      "detections": [
        {"label": "bed", "bbox": [535, 235, 1000, 872], "confidence": 0.99},
        {"label": "nightstand", "bbox": [702, 0, 893, 270], "confidence": 0.98},
        {"label": "sheer_curtains", "bbox": [43, 532, 650, 755], "confidence": 0.97},
        {"label": "roller_blind", "bbox": [21, 747, 260, 874], "confidence": 0.96},
        {"label": "window", "bbox": [232, 746, 604, 856], "confidence": 0.98},
        {"label": "floor_lamp", "bbox": [421, 520, 563, 541], "confidence": 0.95},
        {"label": "sockets", "bbox": [676, 142, 715, 226], "confidence": 0.91},
        {"label": "flower_vase", "bbox": [578, 0, 753, 76], "confidence": 0.94},
        {"label": "floor", "bbox": [743, 1, 1000, 1000], "confidence": 0.99},
        {"label": "wall", "bbox": [0, 0, 748, 541], "confidence": 0.99},
        {"label": "ceiling", "bbox": [0, 107, 185, 622], "confidence": 0.98}
      ]
    }

    asyncio.run(generate_masks_from_gemini(image_path, gemini_data))
