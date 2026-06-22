import asyncio
import os
import sys
import torch
import numpy as np
from PIL import Image, ImageDraw
from transformers import AutoProcessor, AutoModelForCausalLM

# Добавляем корневую папку проекта в sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from providers.vision.sam_provider import SAMProvider
from core.vision.contours import extract_smooth_svg_path

async def generate_premium_contours(image_path: str):
    print(f"--- Запуск ПРЕМИУМ теста (Florence-2 + SAM2) для: {image_path} ---")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch_dtype = torch.float16 if torch.cuda.is_available() else torch.float32

    # 1. Загрузка Florence-2 для "умной" детекции
    model_id = 'microsoft/Florence-2-base'
    print(f"Загрузка Florence-2...")
    florence_model = AutoModelForCausalLM.from_pretrained(
        model_id,
        trust_remote_code=True,
        dtype=torch_dtype,
        attn_implementation="eager"
    ).to(device)
    florence_processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)

    # 2. Инициализация SAM2 для точных контуров
    print(f"Загрузка SAM2...")
    sam = SAMProvider()

    image = Image.open(image_path).convert("RGB")

    # Промпт для поиска специфических объектов
    task_prompt = "<CAPTION_TO_PHRASE_GROUNDING>"
    text_input = "curtains, window, lamp, nightstand, bed, floor, ceiling, wall, socket, radiator"

    print(f"Анализ Florence-2: ищем {text_input}...")
    inputs = florence_processor(text=task_prompt + text_input, images=image, return_tensors="pt").to(device, torch_dtype)

    generated_ids = florence_model.generate(
        input_ids=inputs["input_ids"],
        pixel_values=inputs["pixel_values"],
        max_new_tokens=1024,
        num_beams=3,
        use_cache=False
    )

    generated_text = florence_processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
    parsed_answer = florence_processor.post_process_generation(generated_text, task=task_prompt, image_size=(image.width, image.height))
    results = parsed_answer[task_prompt]

    print(f"Найдено объектов: {len(results['labels'])}. Начинаем высокоточную сегментацию...")

    # Создаем холст для отрисовки контуров
    result_img = image.copy()
    overlay = Image.new('RGBA', image.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 3. Для каждого бокса от Florence запускаем SAM2
    for i, (bbox, label) in enumerate(zip(results['bboxes'], results['labels'])):
        print(f" [%] Сегментация {label}...")
        try:
            # SAM2 получает BOX и выдает маску
            mask_path = await sam.click_segmentation(image_path, box=bbox)

            if mask_path and os.path.exists(mask_path):
                # Превращаем маску в плавный SVG контур (просто для лога)
                svg_path = extract_smooth_svg_path(mask_path)

                # Отрисовываем маску на картинке для наглядности
                mask_img = Image.open(mask_path).convert('L')
                mask_arr = np.array(mask_img)

                # Рисуем контур (упрощенно через PIL для теста)
                # В реальном приложении это будет SVG на фронтенде
                color = (124, 58, 237, 100) # Фиолетовый полупрозрачный
                mask_indices = np.where(mask_arr > 127)
                for y, x in zip(mask_indices[0], mask_indices[1]):
                    overlay.putpixel((x, y), color)

                # Рисуем рамку и подпись
                draw.rectangle(bbox, outline=(124, 58, 237, 255), width=2)
                draw.text((bbox[0]+5, bbox[1]+5), label, fill=(255, 255, 255, 255))
        except Exception as e:
            print(f" [!] Ошибка сегментации {label}: {e}")

    # Совмещаем слои
    final_output = Image.alpha_composite(result_img.convert('RGBA'), overlay)
    output_path = "data/premium_contours_test.png"
    final_output.save(output_path)

    print(f"\n--- ГОТОВО! ---")
    print(f"Результат с ПЛАВНЫМИ КОНТУРАМИ сохранен в: {output_path}")

if __name__ == "__main__":
    image_path = "data/system/uploads/uploads_28228b40.jpg"
    asyncio.run(generate_premium_contours(image_path))
