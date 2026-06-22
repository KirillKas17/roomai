# RoomAI Product Evolution & Visual Quality Plan

Этот документ содержит детальный план продуктовой, визуальной и UX-эволюции системы RoomAI для перевода ее из состояния стабильного инженерного фундамента в визуально превосходный премиальный продукт.

---

## 1. VISUAL QUALITY PROBLEMS

### Анализ дефектов и технические причины:

*   **Размытие текстур на границах маски (Texture Blending):**
    *   *Причина:* Традиционное размытие маски по Гауссу (Gaussian blur) перед композитингом стирает высокочастотные детали (текстуру дерева, ткани, обоев), создавая мутный ореол на границе оригинального фото и генерации.
    *   *Этап:* Stage 5: Compositing.
    *   *Решение:* Использование градиентного смешивания Пуассона (Poisson Blending) или частотного разделения (Frequency-Separated Blending).
*   **Несоответствие освещения (Lighting Mismatch):**
    *   *Причина:* При Crop-инпейнте диффузионная модель (SDXL) не имеет контекста источников света, находящихся за пределами кропа. Объект генерируется со случайным направлением света.
    *   *Этап:* Stage 3/4: Diffusion Inference.
    *   *Решение:* Оценка глобальной карты освещения и постобработка через модели светового контроля (IC-Light).
*   **Отсутствие теней соприкосновения (Contact Shadows & Grounding):**
    *   *Причина:* Маска сегментации SAM2 обрезается строго по контуру мебели, отсекая тень. Из-за этого новый объект кажется "летящим в воздухе".
    *   *Этап:* Stage 2/5: Mask Processing & Compositing.
    *   *Решение:* Расширение маски кропа вниз (Padding-bottom) и наложение мягкой тени в режиме Multiply.
*   **Искажение перспективы и масштаба (Perspective & Scale Drift):**
    *   *Причина:* Модель пытается вписать объект в форму маски без учета трехмерной глубины кадра. Кресла получаются слишком большими или плоскими.
    *   *Этап:* Stage 2: Execution Planning.
    *   *Решение:* Оценка карты глубин (Depth Anything V2) и передача жесткого структурного каркаса в ControlNet Depth (сила 0.75+).
*   **Пластиковый "over-smoothed" вид SDXL:**
    *   *Причина:* Низкое число шагов или VAE-декодирование сглаживает микротекстуры.
    *   *Этап:* Stage 4: Quality Refinement.
    *   *Решение:* Latent Upscale с низким Denoising Strength (0.18) + инжекция текстурного шума (Film Grain).

---

## 2. TOP 10 QUALITY IMPROVEMENTS

1.  **IC-Light (Illuminating Control) Pass (Relighting):** Пост-обработка сгенерированной области для точной подгонки света под HDR-карту оригинальной комнаты.
    *   *Impact: High | Complexity: High | GPU Cost: Medium*
2.  **Contact Shadow Generation Pipeline:** Автоматическое расширение маски вниз на 15% с блендингом через Multiply для реалистичного "заземления" мебели на полу.
    *   *Impact: High | Complexity: Medium | GPU Cost: Low*
3.  **Tiled Detail Refinement (ControlNet Tile):** Локальный апскейл кропа с использованием ControlNet Tile на низком denoising strength (0.2) для прорисовки текстур.
    *   *Impact: High | Complexity: High | GPU Cost: High*
4.  **Frequency-Separated Blending:** Сшивание границ генерации без размытия высокочастотных текстур.
    *   *Impact: Medium | Complexity: Medium | GPU Cost: Low*
5.  **IP-Adapter Style Transfer:** Перенос текстур дерева, кожи или ткани с оригинальных объектов комнаты на новые.
    *   *Impact: High | Complexity: High | GPU Cost: Medium*
6.  **Depth-guided Mask Dilate/Erode:** Динамическое изменение границ маски на основе карты глубины для сглаживания переходов.
    *   *Impact: Medium | Complexity: Low | GPU Cost: Low*
7.  **Auto-resolution Latent Upscale (1024px+):** Интеграция качественного апскейлера на втором шаге генерации.
    *   *Impact: High | Complexity: Medium | GPU Cost: High*
8.  **Poisson Blend Compositing:** Алгоритм градиентного смешивания для выравнивания цветовой гаммы вставленного объекта.
    *   *Impact: Medium | Complexity: Medium | GPU Cost: Low*
9.  **VLM-based Material Prompting:** Автоматическое дополнение промптов вокабуляром материалов ("boucle fabric", "matte oak wood") на основе Scene Graph.
    *   *Impact: Medium | Complexity: Medium | GPU Cost: Low*
10. **Texture Noise Injection (Film Grain):** Наложение тонкого монохроматического шума для устранения эффекта "пластиковости" диффузии.
    *   *Impact: Medium | Complexity: Low | GPU Cost: Low*

---

## 3. PREMIUM UX REDESIGN

*   **Эстетика Figma & Linear:** Темный графитовый интерфейс (Dark Mode First), тонкие разделительные линии (`rgba(255,255,255,0.08)`), эффект матового стекла (backdrop-filter) на плавающих панелях.
*   **Shimmer-маскирование:** При клике на объект маска не появляется мгновенно, а плавно проступает через анимированный радиальный CSS-градиент.
*   **Explainability (Информативность):** Замена классического процента загрузки на микро-строки статуса: `[Estimating Depth Map] -> [Injecting Scandinavian Style] -> [Resolving Shadows]`.
*   **Glow-подсветка наведения:** Подсвечивание распознанных YOLO-объектов мягким изумрудным градиентным свечением при наведении курсора.
*   **Инерционный Compare Slider:** Перетаскивание слайдера "до/после" с физикой затухания и инерции (spring physics).
*   **Interactive Version Tree:** Замена линейного таймлайна на красивое интерактивное дерево версий с кривыми Безье и анимацией зума при переходах.
*   **Auto-Prompt Assist:** Контекстные подсказки ("чипсы") стилей и материалов, меняющиеся в зависимости от типа комнаты.

---

## 4. IDEAL MASKING SYSTEM

### Распределение нагрузки:
*   **Client-side (Браузер, WebGL/Canvas):**
    *   Отрисовка фиолетового премиального оверлея маски (`rgba(139, 92, 246, 0.4)`).
    *   Растровое рисование и стирание кистью (Brush, Eraser) с мгновенным откликом (60fps, 0ms латентность).
    *   Отображение SVG-точек кликов SAM2 с пульсирующей анимацией.
*   **Server-side (FastAPI + SAM2):**
    *   Хранение эмбеддингов SAM2 в RAM сессии (доступность < 50ms).
    *   Расчет маски по координатам кликов и отправка маски в RLE/PNG формате на клиент.
    *   Объединение масок: логическое сложение (OpenCV `bitwise_or`) векторной маски SAM2 и растровой маски кисти, присланной с клиента.

---

## 5. ROOMAI V2 GENERATION PIPELINE

```mermaid
graph TD
    A[Upload Image] --> B[Depth Anything V2 & SegFormer Map]
    B --> C[VLM Scene Graph & Light Source Analysis]
    C --> D[Stage 2: Execution Planning & Intent Routing]
    D --> E[Stage 3: Fast Preview Pass (LCM, 384px, steps=6, ControlNet Depth=0.4)]
    E --> F[SSE preview_url stream to Client]
    E --> G[Stage 4: Quality Refinement Pass (SDXL, 1024px, steps=28, ControlNet Depth=0.75)]
    G --> H[Stage 5: IC-Light Relighting Pass]
    H --> I[Stage 6: Contact Shadow & Compositing (Poisson Blending)]
    I --> J[Stage 7: Critic Reroll (YOLO & Material Match Evaluation)]
    J -- Score < 0.85 --> D
    J -- Score >= 0.85 --> K[Final Output & Create Version Node]
```

*   **Роль ControlNet Depth:** На этапе Preview сила ControlNet снижена до 0.4 (дает модели свободу вариаций дизайна). На этапе Quality Refinement сила зафиксирована на 0.75 (жестко удерживает перспективу помещения, углы стен и пропорции мебели).
*   **Reroll & Critique Strategy:** Бэкенд-критик (YOLO + Scene Graph) автоматически считывает класс объекта в сгенерированной области. Если сгенерирован несовместимый объект или нарушена гамма материалов, таска уходит на авто-реролл с изменением сида и адаптивным снижением `strength`.

---

## 6. ONE KILLER FEATURE

### Киллер-фича: "Smart Relighting Canvas" (Интерактивный Холст Световой Гармонизации)

*   **Суть:** Инструмент в UI, позволяющий пользователю перетаскивать виртуальный источник света (солнце, люстра, торшер) прямо по холсту. Бэкенд динамически пересчитывает карту нормалей поверхностей (Surface Normals) и перерисовывает освещение, блики и тени на всех объектах комнаты.
*   **Почему это создает ров (moat):** Большинство ИИ-приложений интерьеров выдают плоские, коллажные картинки, где вставленная мебель выглядит чужеродно. Умный свет делает изображение 100% реалистичным и фотогеничным. Дизайнеры смогут демонстрировать клиентам дневной, вечерний и ночной сценарии освещения комнаты за один клик.
*   **Технический стек:** Расчет нормалей через Depth Anything V2 + интеграция модели **IC-Light** (Illuminating Control) на стадии пост-обработки бэкенда.

---

## 7. IMPLEMENTATION PRIORITY ORDER

1.  **Priority 1: Contact Shadow Pipeline & Frequency-Separated Blending (Visual Quality P0)**
    *   *Результат:* Решает проблему "левитирующей" мебели и размытых краев масок.
2.  **Priority 2: SAM2 + Canvas Brush Hybrid Masking UI (UX P0)**
    *   *Результат:* Позволяет пользователям вручную корректировать маску SAM2 в сложных зонах.
3.  **Priority 3: IC-Light Relighting Pass (Visual Quality P1)**
    *   *Результат:* Обеспечивает точное совпадение света сгенерированного объекта и оригинальной комнаты.
4.  **Priority 4: Premium Dark UI, Shimmer effects & Explainability logs (UX P1)**
    *   *Результат:* Увеличивает perceived speed и создает визуальный образ премиального продукта (Figma-style).
5.  **Priority 5: Interactive Version Tree Navigation Component (UX P2)**
    *   *Результат:* Интегрирует серверное дерево версий в визуальный интерфейс таймлайна.
