import torch
from transformers import AutoProcessor, AutoModelForCausalLM
from PIL import Image, ImageDraw
import os
import sys

# Добавляем корневую папку проекта в sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

def test_florence_detection(image_path: str):
    print(f"--- Запуск локального теста Florence-2 для: {image_path} ---")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    torch_dtype = torch.float16 if torch.cuda.is_available() else torch.float32

    model_id = 'microsoft/Florence-2-base'
    print(f"Загрузка модели {model_id} на {device}...")

    try:
        model = AutoModelForCausalLM.from_pretrained(
            model_id,
            trust_remote_code=True,
            torch_dtype=torch_dtype,
            attn_implementation="eager"
        ).to(device)
        processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
    except Exception as e:
        print(f"Ошибка при загрузке модели: {e}")
        return

    image = Image.open(image_path).convert("RGB")

    # Промпт для поиска специфических объектов интерьера
    # Florence-2 поддерживает специальные теги. <CAPTION_TO_PHRASE_GROUNDING> ищет объекты по тексту
    task_prompt = "<CAPTION_TO_PHRASE_GROUNDING>"
    text_input = "curtains, window, lamp, nightstand, bed, floor, ceiling, wall, socket, radiator"

    print(f"Анализ изображения с промптом: {text_input}...")

    inputs = processor(text=task_prompt + text_input, images=image, return_tensors="pt").to(device, torch_dtype)

    generated_ids = model.generate(
        input_ids=inputs["input_ids"],
        pixel_values=inputs["pixel_values"],
        max_new_tokens=1024,
        early_stopping=False,
        do_sample=False,
        num_beams=3,
        use_cache=False
    )

    generated_text = processor.batch_decode(generated_ids, skip_special_tokens=False)[0]
    parsed_answer = processor.post_process_generation(generated_text, task=task_prompt, image_size=(image.width, image.height))

    print("\n[РЕЗУЛЬТАТЫ ДЕТЕКЦИИ]:")
    results = parsed_answer[task_prompt]

    # Отрисовка для визуальной проверки
    draw = ImageDraw.Draw(image)
    for bbox, label in zip(results['bboxes'], results['labels']):
        print(f" - Найдено: {label} | Координаты: {bbox}")
        draw.rectangle(bbox, outline="red", width=3)
        draw.text((bbox[0], bbox[1] - 10), label, fill="red")

    output_path = "data/florence_test_result.png"
    os.makedirs("data", exist_ok=True)
    image.save(output_path)
    print(f"\nТестовый результат сохранен в: {output_path}")
    print("--- Тест завершен ---")

if __name__ == "__main__":
    # Тестируем на конкретном изображении спальни
    image_path = "data/system/uploads/uploads_28228b40.jpg"
    if os.path.exists(image_path):
        test_florence_detection(image_path)
    else:
        import glob
        uploads = glob.glob("data/system/uploads/*.jpg")
        if uploads:
            test_florence_detection(uploads[0])
        else:
            print("Изображений для теста не найдено.")
