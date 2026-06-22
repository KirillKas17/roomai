# Навык: Генерация и обработка изображений (generate_and_process_images)

Этот навык описывает методы работы с изображениями и интеграции ML-моделей генерации и компьютерного зрения (Vision) в проекте RoomAI.

---

## 1. Обработка изображений (Pillow и OpenCV)

Для манипуляций с исходными изображениями комнат и масками используются библиотеки `Pillow` (PIL) и `OpenCV`.

### Основные операции:
* **Чтение и сохранение с сохранением формата:**
  ```python
  from PIL import Image
  import cv2
  import numpy as np

  # Загрузка через PIL (рекомендуется для сохранения метаданных)
  img = Image.open("path/to/image.jpg").convert("RGB")

  # Загрузка через OpenCV (для низкоуровневой обработки матриц)
  cv_img = cv2.imread("path/to/image.jpg")
  cv_img_rgb = cv2.cvtColor(cv_img, cv2.COLOR_BGR2RGB)
  ```

* **Работа с масками (Inpainting Mask):**
  Маска для Stable Diffusion должна быть одноканальным (черно-белым) изображением, где белый цвет (`255`) обозначает изменяемую зону, а черный (`0`) — защищенную от изменений.
  ```python
  # Преобразование цветной маски в бинарную
  gray_mask = cv2.cvtColor(cv_mask, cv2.COLOR_BGR2GRAY)
  _, binary_mask = cv2.threshold(gray_mask, 127, 255, cv2.THRESH_BINARY)
  ```

---

## 2. Интеграция с моделями Vision (SAM & Depth Anything)

Перед генерацией сцена часто анализируется для понимания геометрии и объектов.

### А) Автоматическая сегментация (SAM)
Используется провайдер `SAMProvider` из [providers/vision/sam_provider.py](file:///C:/Users/1/Desktop/roomai/providers/vision/sam_provider.py).
* Передавайте изображение и координаты клика (точки) пользователя.
* SAM возвращает бинарную маску выделенного объекта (например, кресла или стены).

### Б) Карта глубины (Depth Anything V2)
Используется провайдер `DepthProvider` из [providers/vision/depth_provider.py](file:///C:/Users/1/Desktop/roomai/providers/vision/depth_provider.py).
* Оценивает 3D-геометрию комнаты по 2D-фотографии.
* Результат (карта глубины) используется в качестве контрольного изображения для ControlNet.

---

## 3. Генерация изображений (Diffusers & ControlNet)

Логика генерации реализована в [providers/generation/diffusers_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/diffusers_provider.py).

### Параметры пайплайна Stable Diffusion Inpainting:
* **Prompt:** Описание того, что должно появиться в выделенной зоне (например, `"modern luxury sofa, scandinavian style, highly detailed"`).
* **Negative Prompt:** Что нужно исключить из генерации (например, `"low quality, distorted, extra legs"`).
* **Control Image / Depth Map:** Используется вместе с `ControlNet` для того, чтобы геометрия новой мебели или стен точно соответствовала структуре оригинальной комнаты.
* **Denoising Strength (Strength):** Задает степень изменения (0.0 — без изменений, 1.0 — полное перерисовывание). Для инпейнта мебели оптимально `0.6 - 0.8`.

### Обеспечение воспроизводимости:
Каждая генерация обязана использовать фиксированный `seed`. Все метаданные генерации (seed, prompt, strength, steps, ID модели) сохраняются в метаданных версии проекта.
```python
import torch

generator = torch.Generator(device="cuda").manual_seed(seed)
result = pipe(prompt=prompt, image=image, mask_image=mask_image, generator=generator).images[0]
```
