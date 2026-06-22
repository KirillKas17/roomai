import os
import base64
import json
import requests
from dotenv import load_dotenv
from PIL import Image, ImageDraw

load_dotenv()

def test_gemini_vision_detection(image_path: str):
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        print("Ошибка: OPENROUTER_API_KEY не найден в .env")
        return

    print(f"--- Запуск API теста Gemini (через OpenRouter) для: {image_path} ---")

    with open(image_path, "rb") as f:
        base64_image = base64.b64encode(f.read()).decode("utf-8")

    # Системный промпт для детекции
    prompt = (
        "Identify and locate the following objects in the image: curtains, window, lamp, nightstand, radiator, socket. "
        "For each object, provide the bounding box in the format [ymin, xmin, ymax, xmax] "
        "where coordinates are normalized from 0 to 1000. Return ONLY a valid JSON object."
    )

    print("Отправка запроса к Gemini 1.5 Flash...")

    try:
        response = requests.post(
            url="https://openrouter.ai/api/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json"
            },
            data=json.dumps({
                "model": "google/gemini-2.0-flash-exp:free",
                "messages": [
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt},
                            {
                                "type": "image_url",
                                "image_url": {
                                    "url": f"data:image/jpeg;base64,{base64_image}"
                                }
                            }
                        ]
                    }
                ],
                "response_format": {"type": "json_object"}
            })
        )

        result = response.json()
        content = result['choices'][0]['message']['content']
        detected_data = json.loads(content)

        print("\n[ОТВЕТ GEMINI]:")
        print(json.dumps(detected_data, indent=2))

        # Отрисовка результатов
        img = Image.open(image_path).convert("RGB")
        draw = ImageDraw.Draw(img)
        w, h = img.size

        # Обычно Gemini возвращает список объектов
        # Логика отрисовки зависит от точного формата JSON ответа
        objects = detected_data.get("objects") or detected_data.get("detections") or detected_data

        if isinstance(objects, dict):
            for label, coords in objects.items():
                if isinstance(coords, list) and len(coords) == 4:
                    ymin, xmin, ymax, xmax = coords
                    # Денормализация 1000 -> px
                    left, top, right, bottom = xmin * w / 1000, ymin * h / 1000, xmax * w / 1000, ymax * h / 1000
                    draw.rectangle([left, top, right, bottom], outline="green", width=4)
                    draw.text((left, top - 15), str(label), fill="green")

        output_path = "data/gemini_test_result.png"
        img.save(output_path)
        print(f"\nВизуализация сохранена в: {output_path}")

    except Exception as e:
        print(f"Ошибка при вызове API: {e}")
        if 'response' in locals():
            print(f"Ответ сервера: {response.text}")

if __name__ == "__main__":
    import glob
    uploads = glob.glob("data/system/uploads/*.jpg")
    if uploads:
        test_gemini_vision_detection(uploads[0])
    else:
        print("В папке data/system/uploads/ не найдено изображений для теста.")
