# ROOMAI — ПОЛНЫЙ ТЕХНИЧЕСКИЙ walkthrough И АУДИТ RUNTIME-СИСТЕМЫ

Этот документ представляет собой подробное инженерное описание архитектуры, runtime-процессов, используемых AI-моделей, логики оркестрации и механизмов управления памятью в проекте RoomAI. Здесь зафиксировано реальное состояние системы на основе анализа исходного кода, без маркетинговых упрощений.

---

## SECTION 1 — ACTIVE AI STACK (АКТИВНЫЙ ИИ-СТЕК)

В таблице ниже приведена подробная карта всех моделей и алгоритмических компонентов, задействованных в текущей версии RoomAI:

| Component | Real/Mock | Model / Algorithm | Checkpoint | Purpose | Runtime Strategy & Memory Management |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Stable Diffusion** | **Real** | SDXL Text2Image / Image2Image | `Lykon/juggernaut-xl-v8` | Генерация новых интерьеров и изменение стилей | Загружается по требованию через [ModelManager](file:///C:/Users/1/Desktop/roomai/core/generation/model_manager.py). Работает на GPU (`cuda`). Поддерживает оптимизации VRAM: attention slicing, CPU offloading. Выгружается при смене контекста на SAM/Depth. |
| **Inpainting** | **Real** | SDXL Inpainting | `OzzyGT/Juggernaut-XL-Inpaint-v8` | Локальное редактирование (замена/перекраска) объектов по маске | Загружается через `AutoPipelineForInpainting` в [ModelManager](file:///C:/Users/1/Desktop/roomai/core/generation/model_manager.py). Выгружается для освобождения VRAM. При OOM снижает разрешение до 384px. |
| **ControlNet** | **Real** | ControlNet Depth SDXL | `diffusers/controlnet-depth-sdxl-1.0` | Сохранение геометрии помещения при редизайне | Загружается как дополнительный кондиционирующий слой для SDXL пайплайна при значении `preserve_geometry=True` в [ControlNetProvider](file:///C:/Users/1/Desktop/roomai/providers/generation/controlnet_provider.py). |
| **YOLO** | **Real** | YOLOv8 Nano | `yolov8n.pt` | Детекция объектов мебели на исходном снимке | Обернута в [YOLOProvider](file:///C:/Users/1/Desktop/roomai/providers/vision/object_detection/yolo_provider.py). Загружается на GPU/CPU. Является **resident** моделью в [ModelLifecycleManager](file:///C:/Users/1/Desktop/roomai/core/generation/lifecycle_manager.py) (не выгружается из-за малого размера ~15 MB). |
| **SAM2** | **Real** | Segment Anything 2 (Hiera Tiny) | `models/sam2_hiera_tiny.pt` | Выделение пиксельных масок объектов по кликам | Управляется через [SAMProvider](file:///C:/Users/1/Desktop/roomai/providers/vision/sam_provider.py). Выгружается сразу после инференса, если активирован `vision.low_vram=True` в конфиге. |
| **Depth Anything** | **Real** | Depth Anything V2 Small | `depth-anything/Depth-Anything-V2-Small-hf` | Построение карты глубины для ControlNet | Обернута в [DepthProvider](file:///C:/Users/1/Desktop/roomai/providers/vision/depth_provider.py) с использованием HuggingFace `transformers` pipeline. Выгружается сразу после работы при лимите VRAM. |
| **Style Analysis** | **Real** | Цветовые и гистограммные эвристики | *Нет (алгоритмический)* | Определение яркости, насыщенности, контраста и тона | Обернут в [StyleProvider](file:///C:/Users/1/Desktop/roomai/providers/vision/style_provider.py) и [scene_inference.py](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/scene_inference.py). Выполняется на CPU детерминированно с использованием `numpy` и `PIL`. |
| **Intent Routing** | **Real** | Rule-based классификатор | *Нет (алгоритмический)* | Определение намерений по тексту и выбранным зонам | Обернут в [TransformationIntelligence](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/transformation_intelligence.py) и [IntentRouter](file:///C:/Users/1/Desktop/roomai/core/router/intent_router.py). |
| **LLM Orchestration** | **Partial** / **Mock** | Llama3 / GPT-3.5 via API / Local | `llama3` (Ollama) / `openai/gpt-3.5-turbo` | Разбор промпта в JSON и его детальное расширение | Работает через [OllamaProvider](file:///C:/Users/1/Desktop/roomai/providers/llm/ollama_provider.py) или [OpenRouterProvider](file:///C:/Users/1/Desktop/roomai/providers/llm/openrouter_provider.py). В случае сбоя или отсутствия ключей/сервисов падает в жестко захардкоженный JSON-заглушку. |
| **Prompt Enhancement**| **Partial** / **Mock** | LLM + Static Rule-Based Fallback | *Нет / LLM Model* | Генерация детальных подсказок для SDXL | Описан в [PromptEnhancer](file:///C:/Users/1/Desktop/roomai/core/router/prompt_enhancer.py). При ошибках LLM переключается в **Degraded Mode**, добавляя статические теги стилей. |
| **Scene Graph** | **Real** | Структура SceneGraph | *Нет (алгоритмический)* | Построение графа объектов и метаданных комнаты | Описан в [SceneGraphBuilder](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/scene_graph.py). Объединяет детекции YOLO и инференс стилей. |
| **Runtime Cache** | **Real** | Кэш в оперативной памяти | *Нет* | Кэширование масок глубины и графов сцены | [RuntimeCache](file:///C:/Users/1/Desktop/roomai/core/generation/runtime_cache.py) хранит результаты ресурсоемких операций во избежание повторного инференса SAM/Depth. |
| **SSE Streaming** | **Real** | Server-Sent Events | *Нет* | Передача прогресса генерации на фронтенд | Реализован в [tasks.py](file:///C:/Users/1/Desktop/roomai/api/routes/tasks.py) через `EventSourceResponse` с интервалом опроса БД в 0.5с. |
| **Queue System** | **Real** | Фоновая очередь на asyncio | *Нет* | Асинхронное выполнение генерационных тасок | [QueueManager](file:///C:/Users/1/Desktop/roomai/core/queue/manager.py) с использованием `asyncio.Queue` и пула фоновых воркеров. |

---

## SECTION 2 — REAL PIPELINE TRACE (ТРАССИРОВКА СКВОЗНОГО ПРОЦЕССА)

Ниже представлена пошаговая трассировка выполнения запроса от клика пользователя до отображения результата:

```mermaid
sequenceDiagram
    autonumber
    actor User as Пользователь (Фронтенд)
    participant API as FastAPI Router
    participant Queue as QueueManager
    participant Worker as WorkerPool
    participant TI as TransformationIntelligence
    participant Lifec as ModelLifecycleManager
    participant MM as ModelManager
    participant DB as SQLite DB
    participant Asset as AssetManager

    User->>API: POST /api/v1/tasks/ (снимки, промпт, стиль, референс)
    activate API
    API->>TI: analyze(image_path, prompt, style, object)
    activate TI
    Note over TI: Запуск YOLO (Детекция мебели)
    Note over TI: Запуск Style (Анализ HSV гистограмм)
    Note over TI: Вычисление Transformation Scores & Decisions
    TI-->>API: decision DTO (steps, cfg, strength, pipeline, provider)
    deactivate TI
    API->>DB: Запись Project (при необходимости) и Task (PENDING)
    API->>Queue: enqueue(task)
    API-->>User: Возврат TaskDTO (ID, trace_id, status=PENDING)
    deactivate API

    User->>API: GET /api/v1/tasks/{id}/stream (SSE EventSource)
    activate API

    rect rgb(200, 220, 240)
        Note over Worker: Воркер забирает задачу из очереди
        Worker->>DB: Обновление статуса: PROCESSING, stage: PREPROCESS
        API-->>User: SSE Event: update (stage=PREPROCESS)
    end

    rect rgb(220, 240, 220)
        Note over Worker: stage: PROMPT_PARSE
        Worker->>Lifec: prepare_for("yolo")
        Note over Worker: Сборка промпта через PromptComposer (объединение Intent, Style, Quality, Ref)
        API-->>User: SSE Event: update (stage=PROMPT_PARSE)
    end

    rect rgb(240, 240, 220)
        Note over Worker: stage: PREPARE_DEPTH (если preserve_geometry=True)
        Worker->>Lifec: prepare_for("depth")
        Worker->>MM: Запуск DepthProvider.estimate_depth()
        API-->>User: SSE Event: update (stage=PREPARE_DEPTH)
    end

    rect rgb(240, 220, 240)
        Note over Worker: stage: MASK_PREPARE (если есть маска или точечная правка)
        Note over Worker: Выделение структурных масок защиты, расширение/размытие маски через MaskProcessor
        API-->>User: SSE Event: update (stage=MASK_PREPARE)
    end

    rect rgb(255, 200, 200)
        Note over Worker: stage: GENERATION
        Worker->>Lifec: prepare_for("sd")
        Worker->>MM: load_pipeline(model_id, pipeline_type)
        Worker->>MM: Инференс SDXL (Juggernaut / RealVis / Inpaint)
        API-->>User: SSE Event: update (stage=GENERATION)
    end

    rect rgb(200, 255, 240)
        Note over Worker: stage: POSTPROCESS & SAVE_RESULTS & CREATE_VERSION
        Worker->>Asset: Сохранение ассета в data/assets/
        Worker->>DB: Регистрация ассетов и создание Version (lineage graph)
        Worker->>DB: Обновление статуса: COMPLETED, stage: COMPLETE
        API-->>User: SSE Event: update (stage=COMPLETE, status=COMPLETED, image_url)
    end
    deactivate API
```

### Детализация программных интерфейсов стадий:

1. **Инициация (Фронтенд)**:
   - Файл: [generate.js](file:///C:/Users/1/Desktop/roomai/frontend/js/core/generate.js) -> метод `runGeneration()`.
   - DTO: `GenerationRequest` (передается как JSON-тело запроса POST к `/api/v1/tasks/`).
2. **Маршрутизация Намерений**:
   - Файл: [tasks.py](file:///C:/Users/1/Desktop/roomai/api/routes/tasks.py) -> функция `create_task()`.
   - Вызывает `TransformationIntelligence.analyze()` в [transformation_intelligence.py](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/transformation_intelligence.py).
   - Выход: Решение `decision` (DTO с параметрами CFG, steps, strength, provider, pipeline_type).
3. **Обработка Стадий в Воркере**:
   - Файл: [executor.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py) -> метод `execute()`.
   - Последовательно вызывает метод `run(self.ctx, task)` у хэндлеров, зарегистрированных в [core/pipeline/stages/](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/).

---

## SECTION 3 — SYSTEM PROMPTS (СИСТЕМНЫЕ ПРОМПТЫ)

Все шаблоны и системные инструкции зафиксированы в коде и не генерируются динамически. Ниже приведены реальные строки:

### 1. Шаблоны Интентов (из [prompt_templates.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_templates.py))
```python
TEMPLATES: dict[str, str] = {
    "remove": "interior photo, background, high quality, professional photography, perfect lighting",
    "recolor": "modern interior, {color} theme, professional design, cinematic lighting",
    "replace": "modern {object}, high resolution, interior design asset, 4k",
    "style": "room interior in {style} style, architectural photography, trend on artstation"
}
```

### 2. Системные инструкции для LLM-генерации (из [prompt_enhancer.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_enhancer.py) и [service.py](file:///C:/Users/1/Desktop/roomai/core/router/service.py))
*   **Инструкция парсинга промпта** (в [service.py](file:///C:/Users/1/Desktop/roomai/core/router/service.py)):
    ```text
    "You are an interior design AI assistant. Parse the user prompt into a JSON object "
    "with the following fields: intent (string), targets (list of strings), "
    "preserve (list of strings), style_keywords (list of strings), quality_mode (string). "
    "CRITICAL RULES: \n"
    "1. NEVER touch window geometry or the view outside unless explicitly instructed.\n"
    "2. NEVER change room geometry (walls, ceiling positions) without explicit user instructions.\n"
    "3. Output ONLY valid JSON."
    ```
*   **Инструкция улучшения промпта** (в [prompt_enhancer.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_enhancer.py)):
    ```text
    "You are an expert interior designer. Enhance the user's simple prompt into a highly detailed "
    "Stable Diffusion prompt. \n"
    "CRITICAL RULES: \n"
    "1. NEVER touch window geometry or the view outside unless explicitly instructed.\n"
    "2. NEVER change room geometry (walls, ceiling positions) without explicit user instructions.\n"
    "3. Return ONLY a JSON object with a single key 'enhanced_prompt'. Do not include explanations."
    ```

### 3. Базовый негативный промпт (из [prompt_composer.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_composer.py))
```python
BASE_NEGATIVE_PROMPT = (
    "blurry, grainy, noisy, distorted furniture, warped walls, duplicate objects, "
    "floating furniture, bad perspective, cluttered room, ugly decor, low quality, "
    "artifacts, oversaturated, cartoon, CGI, unrealistic materials"
)
```

### 4. Статический Fallback-улучшатель (Degraded Mode в [prompt_enhancer.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_enhancer.py))
Если LLM недоступна или возвращает невалидный JSON, система дописывает к пользовательскому промпту:
```python
enhanced_prompt += ", highly detailed, photorealistic, 8k resolution, architectural photography, perfect lighting, unreal engine 5 render"
```

---

## SECTION 4 — PROMPT ENGINEERING (РАЗБОР И ФОРМИРОВАНИЕ ПРОМПТОВ)

Промпт для Stable Diffusion формируется послойно в [PromptComposer.compose](file:///C:/Users/1/Desktop/roomai/core/router/prompt_composer.py):

1.  **User Intent Layer (Слой намерения)**: Формируется на основе интента (например, `"complete living room redesign"` или `"a beautiful modern sofa"`).
2.  **Style Layer (Слой стиля)**: Извлекается из карточки выбранного пресета (см. [presets.py](file:///C:/Users/1/Desktop/roomai/core/router/presets.py)). Каждый стиль содержит описание цветовой гаммы, материалов, декора и текстур.
3.  **Lighting & Material Layers (Свет и материалы)**: Описаны в пресетах стиля (например, `"bright natural daylight, soft diffused sun rays"`).
4.  **Aesthetic Layer (Эстетический слой)**: Статический хвост, дописываемый ко всем генерациям:
    `"architectural digest style, pinterest aesthetic, realistic materials, balanced composition, premium interior design, cinematic lighting, high-end apartment"`.

### Реальный пример трансформации:

*   **INPUT пользователя**: Промпт: `"сделай уютнее"`, Стиль: `scandinavian`, Интенсивность: `balanced`, Интент: `full_redesign`, Комната: `living_room`.
*   **FINAL PROMPT**:
    ```text
    complete living room redesign, сделай уютнее, Scandinavian interior style, bright natural daylight, soft diffused sun rays, finishes with light oak, pine wood, natural linen fabrics, wool knits, clean lines, open airy space, clutter-free layout, hygge atmosphere, professional interior design photography, architectural shot, architectural digest style, pinterest aesthetic, realistic materials, balanced composition, premium interior design, cinematic lighting, high-end apartment
    ```
*   **NEGATIVE PROMPT**:
    ```text
    blurry, grainy, noisy, distorted furniture, warped walls, duplicate objects, floating furniture, bad perspective, cluttered room, ugly decor, low quality, artifacts, oversaturated, cartoon, CGI, unrealistic materials
    ```

---

## SECTION 5 — INTENT ENGINE (ЛОГИКА НАМЕРЕНИЙ И ОРКЕСТРАЦИИ)

Оркестратор RoomAI **не является нейросетью** для верхнеуровневого принятия решений. Это гибридная **экспертная система (Rule Engine)**, основанная на ключевых словах и математических порогах.

### 1. Детекция намерений (Intent Detection)
Осуществляется поиском подстрок из словаря `INTENT_KEYWORDS` в [transformation_intelligence.py](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/transformation_intelligence.py):
*   `full_redesign` активируется при наличии слов: *полный, капитальный, полностью, все, комната, complete, total, redesign* и т.д.
*   `replace_object` активируется при наличии слов: *замени, поменяй, обнови, replace, change, new*.
*   Если на холсте выделена зона или выбран конкретный объект, интент принудительно переопределяется на локальную правку (`replace_object` / `recolor_object` / `remove_object`).

### 2. Математический скоринг
*   **Scene Completeness Score**:
    Считается количество крупных объектов мебели (диваны, кровати, столы, холодильники), найденных YOLOv8.
    *   0 объектов: `completeness = 0.15` (пустая комната).
    *   1 объект: `completeness = 0.35`.
    *   2-3 объекта: `completeness = 0.60`.
    *   >3 объектов: `completeness = 0.85`.
*   **Redesign Intensity Score (Базовая сила `strength` для SDXL)**:
    Зависит от определенного интента:
    *   `remove`/`recolor` = 0.35.
    *   `replace` = 0.45.
    *   `lighting`/`decor` = 0.50.
    *   `change_style` = 0.70.
    *   `full_redesign` = 0.80.
    *   Если комната пустая (`completeness < 0.4`), интенсивность редизайна для `full_redesign` завышается до `0.90` (чтобы заставить SDXL активно генерировать новую мебель на пустом месте).
    *   Корректируется лингвистическими маркерами: слова «слегка», «чуть» снижают интенсивность на `-0.20`; слова «полностью», «кардинально» повышают на `+0.15`.
*   **Geometry Preservation Score**:
    *   При локальных правках принудительно равен `0.95`.
    *   При интенсивности редизайна > 0.85 снижается до `0.55` (допускается перепланировка перегородок).
    *   Маркеры «геометрия», «стены» жестко выставляют `0.98`, а маркер «с нуля» роняет до `0.40`.
    *   Если результирующий скор > 0.65, флаг `preserve_geometry` устанавливается в `True` (подключается ControlNet Depth).

---

## SECTION 6 — REAL MODEL SETTINGS (РЕАЛЬНЫЕ НАСТРОЙКИ ГЕНЕРАЦИИ)

Настройки жестко прописаны в коде генерационного пайплайна [GenerationStage.run](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) и DTO роутинга:

### 1. Капитальный редизайн (FULL REDESIGN / CHANGE STYLE)
*   **Пайплайн**: `controlnet_inpaint` (если `preserve_geometry=True`) или `img2img` (если `preserve_geometry=False`).
*   **Модель по умолчанию**: `Lykon/juggernaut-xl-v8`.
*   **Шаги (Steps)**: 24 (если интенсивность низкая — 18 шагов, если высокая — 28 шагов).
*   **CFG (Guidance Scale)**: 6.0 (с возможностью динамического изменения от 5.5 до 6.5 в зависимости от интенсивности).
*   **Внимание**: Код [GenerationStage.run](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) жестко прижимает (clamps) любое значение CFG, переданное пользователем, к безопасному диапазону `[5.0, 7.0]`.
*   **Сила изменения (Strength)**: Изменяется динамически (обычно `0.70` - `0.85`) на основе скоринга Transformation Intelligence.
*   **Разрешение (Resolution)**: По умолчанию 768.

### 2. Замена объекта (OBJECT REPLACE / INPAINT)
*   **Пайплайн**: `inpaint`.
*   **Модель по умолчанию**: `OzzyGT/Juggernaut-XL-Inpaint-v8`.
*   **Сила изменения (Strength)**: Жестко выставлена в `1.0` в [diffusers_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/diffusers_provider.py#L118) для полной перерисовки области под маской.
*   **Размытие маски (Mask Blur/Soften)**: Обрабатывается в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py#L50). Выполняется расширение маски на 5-8 пикселей и размытие с радиусом 4-10 пикселей для сглаживания краев склейки.

---

## SECTION 7 — RUNTIME MEMORY STRATEGY (УПРАВЛЕНИЕ ВИДЕОПАМЯТЬЮ)

RoomAI спроектирован для работы на локальных потребительских GPU с объемом памяти от 6 ГБ VRAM. Для этого реализована жесткая стратегия смены контекстов моделей.

### 1. Модель жизненного цикла (ModelLifecycleManager)
В файле [lifecycle_manager.py](file:///C:/Users/1/Desktop/roomai/core/generation/lifecycle_manager.py) реализован менеджер, управляющий выгрузкой моделей.
*   Активные типы контекстов: `'yolo'`, `'sam'`, `'sd'`, `'depth'`.
*   **Resident модели**: YOLO (`yolov8n.pt`). Так как ее размер в памяти составляет около 15 МБ, она никогда не выгружается.
*   При переключении контекста (например, с SAM на SD) менеджер:
    1.  Вызывает метод `.unload()` у активного провайдера другого типа.
    2.  Запускает принудительный сборщик мусора Python `gc.collect()`.
    3.  Очищает кэш CUDA через `torch.cuda.empty_cache()`.

### 2. Оптимизации SDXL в ModelManager
Если в `config.yaml` активирован режим `low_vram_mode: true`:
*   Используется точность **float16** (если видеокарта не находится в черном списке, например GTX 1660/1650, где fp16 приводит к генерации черных картинок — для них автоматически включается **float32**).
*   Применяется `pipe.enable_sequential_cpu_offload()` (посегментная загрузка блоков в GPU) или `pipe.enable_model_cpu_offload()`.
*   Включается `pipe.enable_attention_slicing()` (нарезка обсчета внимания на последовательные блоки).

### 3. Защита от OOM (Out Of Memory)
*   **Ограничение разрешения**: Если VRAM видеокарты менее 10 ГБ, максимальное разрешение генерации принудительно урезается до 768px.
*   **Автоматический откат (Graceful Fallback)**: Если во время выполнения шага `GENERATION` в [generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py#L198) происходит сбой (например, PyTorch выкидывает CUDA OOM), блок `except Exception` перехватывает ошибку, понижает целевое разрешение до **384px** и пробует сгенерировать изображение повторно.

---

## SECTION 8 — FRONTEND ORCHESTRATION (ФРОНТЕНД-АРХИТЕКТУРА)

Интерфейс представляет собой реактивное одностраничное приложение (SPA) на Vanilla JS:

### 1. Архитектура стейта
Стейт хранится в центральном реактивном объекте [store](file:///C:/Users/1/Desktop/roomai/frontend/js/core/state.js). Компоненты UI подписываются на изменения стейта через метод `subscribe((state) => { ... })`.

### 2. Логика Server-Sent Events (SSE)
*   При старте генерации вызывается метод `pollTask(taskId)` в [main.js](file:///C:/Users/1/Desktop/roomai/frontend/js/editor/main.js#L234).
*   Создается объект `EventSource('/api/v1/tasks/{taskId}/stream')`.
*   Фронтенд слушает событие `'update'` и обновляет состояние Activity Timeline на основе поля `task.stage`. При получении статуса `completed` или `failed` соединение принудительно закрывается (`eventSource.close()`).

### 3. Интерактивный холст и маскирование (SAM)
*   При загрузке изображения на бэкенд отправляется запрос на `/api/v1/vision/semantic_map`, который возвращает список объектов мебели от YOLO.
*   Фронтенд поверх холста накладывает невидимые HTML-элементы `.object-overlay`.
*   При наведении/клике на объект срабатывает подсветка (Soft Glow) и появляется Floating Action Bar с кнопками быстрых действий (Заменить, Перекрасить, Удалить).
*   При клике на холст координаты `(x, y)` отправляются на эндпоинт `/select_object`. Бэкенд накладывает bounding box YOLO и маску SAM, возвращая маску в формате Base64, которую [CanvasEditor](file:///C:/Users/1/Desktop/roomai/frontend/js/editor/canvas_editor.js) накладывает в качестве активного слоя выделения.

---

## SECTION 9 — REALITY CHECK (ЧЕСТНЫЙ АУДИТ РЕАЛИЗАЦИИ)

Честная классификация компонентов системы по уровню готовности:

### 1. REAL (Полностью работает в продакшене)
*   **Асинхронная очередь задач**: `asyncio.Queue` + фоновые воркеры обрабатывают тяжелые задачи без зависания API.
*   **Смена контекстов VRAM**: `ModelLifecycleManager` реально перераспределяет память между SAM, Depth и Stable Diffusion, предотвращая OOM на картах с 6–8 ГБ.
*   **Локальные AI-модели**: Инференс YOLOv8, SAM2, Depth-Anything V2 и SDXL (Juggernaut/RealVis) полностью локален и работоспособен.
*   **Откатоустойчивость**: Уменьшение разрешения до 384px при генерации в случае сбоев VRAM.
*   **Двустороннее сравнение**: Слайдер сравнения Before/After (`CompareSlider`) работает на чистом CSS/JS.
*   **Интерактивный холст**: Выделение объектов кликом, получение масок SAM и отображение полупрозрачных оверлеев.

### 2. PARTIAL (Работает частично / Требует доработки)
*   **LLM Промпт-инжиниринг**: Провайдеры LLM (Ollama / OpenRouter) часто падают из-за таймаутов или отсутствия локального окружения. Код сильно зависит от статического fallback-режима (Degraded Mode).
*   **Определение границ комнат**: Выделение стен, пола и потолка сделано через координатные эвристики (если клик в верхней четверти экрана — значит кликнули в потолок, в нижней — в пол). Полноценного семантического сегментатора стен в системе пока нет.

### 3. MOCK (Заглушки и симуляции)
*   **LocalBasicProvider**: Полностью симулирует генерацию с помощью PIL (рисует монохромные блоки или блюрит картинку при удалении). Используется только при отладочном флаге `app.mock_mode: true`.
*   **Проекты и Пользователи**: Концепция проектов (`Project`) создана формально. Фронтенд жестко захардкодил один UUID проекта: `c5668b6a-a2c6-439e-a4cf-dbc2e99db645`. База данных SQLite автоматически создает этот проект "на лету" при первом запросе, чтобы не падали внешние ключи.

### 4. ARCHITECTURALLY READY (Подготовлено на уровне интерфейсов)
*   **Cloud Storage**: Реализован абстрактный [BaseStorageProvider](file:///C:/Users/1/Desktop/roomai/providers/storage/base.py) и интеграция с S3, однако в текущей конфигурации все ассеты пишутся на локальный диск в `./data`.
*   **External Generation APIs**: Написан [HuggingFaceProvider](file:///C:/Users/1/Desktop/roomai/providers/generation/huggingface_provider.py) для облачной генерации через Inference API, но по умолчанию система завязана на локальный PyTorch.

---

## SECTION 10 — CURRENT GENERATION QUALITY ANALYSIS (АНАЛИЗ КАЧЕСТВА)

Текущие проблемы качества генерации (зернистость, "каша" на изображениях, мусорные объекты) обусловлены следующими техническими причинами:

1.  **Ограничения SD1.5 в ControlNet**:
    В старых версиях конфигов и провайдеров использовались модели SD1.5, которые физически не способны генерировать мелкие текстуры мебели без искажений на разрешениях выше 512px. Сейчас осуществлен переход на SDXL (`Juggernaut-XL-v8`), что повысило четкость, но требует больше видеопамяти.
2.  **Проблемы сшивки масок (Inpainting artifacts)**:
    При точечной замене объекта (например, стула) SDXL Inpaint может дорисовывать "мусор" по краям маски. Это связано с тем, что резкие переходы маски сбивают модель. Локальное сглаживание маски (`MaskProcessor.soften_mask`) частично решает проблему, но без использования Outpainting/Refiner-моделей идеальной сшивки добиться сложно.
3.  **Отсутствие жестких пространственных ограничений**:
    ControlNet Depth сохраняет перепады глубины, но не понимает семантику. Например, он видит плоскость стола как плоский прямоугольник и может сгенерировать вместо стола кровать или тумбу аналогичной формы. Для решения этого требуется ControlNet Segment (сохраняющий разметку классов объектов).
4.  **Low VRAM пенальти**:
    Включение `sequential_cpu_offload` и `attention_slicing` экономит до 4 ГБ VRAM, но значительно увеличивает время генерации и иногда приводит к накоплению шума (зернистости) из-за особенностей расчета весов на разных шагах инференса.

---

## SECTION 11 — ACTIVE MODELS & CHECKPOINTS (ВЫБРАННЫЕ ЧЕКПОИНТЫ)

В системе прописаны следующие базовые веса:

1.  `Lykon/juggernaut-xl-v8` — выбран в качестве основной Text2Image/Image2Image модели благодаря выдающемуся качеству генерации фотореалистичных интерьеров, правильному рендеру источников света и текстур тканей/дерева.
2.  `OzzyGT/Juggernaut-XL-Inpaint-v8` — инпейнт-версия Juggernaut XL. Необходима для локального редактирования мебели, так как обычный SDXL плохо справляется со сшивкой краев оригинального изображения.
3.  `diffusers/controlnet-depth-sdxl-1.0` — модель ControlNet Depth для SDXL. Позволяет использовать карту глубин от Depth Anything V2 для удержания стен и крупных предметов мебели на своих местах.
4.  `yolov8n.pt` — ультра-легкая модель детектора (nano), скачивается моментально, работает без задержек даже на CPU, покрывая базовые классы интерьера по спецификации COCO (chair, bed, dining table, sofa).

---

## SECTION 12 — DETAILED GENERATION CLICK TRACE (ПОШАГОВЫЙ ЖИЗНЕННЫЙ ЦИКЛ КЛИКА)

Когда пользователь нажимает кнопку **Generate**:

1.  **Сбор данных**: Фронтенд-скрипт [generate.js](file:///C:/Users/1/Desktop/roomai/frontend/js/core/generate.js) собирает данные из `StateStore` (интент, стиль, путь к загруженной комнате, пользовательский текст).
2.  **Экспорт маски**: Если выбран объект или использовалась кисть, экспортируется Base64 маски с холста, загружается на бэкенд через POST `/api/v1/upload/mask` и сохраняется локально. Путь к ней записывается в `payload.mask_path`.
3.  **Запрос к API**: Отправляется POST-запрос на `/api/v1/tasks/` с DTO `GenerationRequest`.
4.  **Transformation Intelligence**: Эндпоинт перехватывает запрос и прогоняет его через `TransformationIntelligence.analyze()`. Рассчитываются скоры и переопределяются параметры (strength, steps, cfg, provider_name), записывая их в `payload.params`.
5.  **Создание задачи в БД**: В базу данных SQLite записывается строка задачи со статусом `pending` и метаданными анализа.
6.  **Постановка в очередь**: Задача отправляется в `asyncio.Queue` через метод `task_queue.enqueue(task)`.
7.  **Ответ клиенту**: Эндпоинт моментально возвращает клиенту созданный `TaskDTO`. Клиент открывает SSE-соединение `/api/v1/tasks/{task_id}/stream`.
8.  **Захват воркером**: Фоновый воркер из `WorkerPool` забирает задачу из очереди, переводит ее статус в `processing` и начинает последовательно запускать стадии пайплайна:
    *   `PREPROCESS`: проверка файлов.
    *   `PROMPT_PARSE`: сборка промпта из слоев и применение негативного промпта.
    *   `PREPARE_DEPTH`: если нужно сохранить планировку, `DepthProvider` строит карту глубины комнаты.
    *   `MASK_PREPARE`: если есть маска, она размывается и сшивается с маской защищенных зон (окон/дверей), детектированных YOLO.
    *   `GENERATION`: освобождается память от SAM/Depth, загружается нужный пайплайн диффузоров в GPU и запускается инференс.
9.  **Сохранение**: Сгенерированная картинка сохраняется в `./data/assets/`, регистрируется в `ArtifactRegistry` и связывается с новой версией проекта в графе версий SQLite.
10. **Завершение**: Задача переводится в статус `completed`. SSE-генератор отправляет финальное событие клиенту. Браузер закрывает SSE-стрим и рендерит картинку в слайдере сравнения.

---

## SECTION 13 — CLOUD MIGRATION READINESS (ГОТОВНОСТЬ К ОБЛАКУ)

Аудит переносимости RoomAI в облако (SaaS):

### 1. READY (Готово к миграции)
*   **Интерфейсы провайдеров**: Логика бэкенда полностью изолирована от конкретных библиотек генерации и LLM с помощью абстрактных базовых классов (`BaseGenerationProvider`, `BaseLLMProvider`, `BaseStorageProvider`).
*   **Асинхронная архитектура**: Пайплайны выполняются в фоновом режиме через очередь, что позволяет легко заменить локальный `asyncio.Queue` на распределенный брокер сообщений (Celery / Redis / RabbitMQ).

### 2. BLOCKERS (Критичные блокеры)
*   **Синхронный жизненный цикл в SQLite**: В SSE-генераторе `/stream` используется цикл с постоянным откатом `db.rollback()` для обхода блокировок транзакций SQLite. В многопользовательской облачной среде это вызовет деградацию базы данных. Требуется немедленный переход на PostgreSQL.

### 3. TECHNICAL DEBT (Технический долг)
*   **Локальные пути в DTO**: Во многих частях системы в качестве идентификаторов ассетов передаются прямые пути к файлам операционной системы (например, `C:\Users\...\data\masks\sam_xxx.png`). В облаке это полностью сломает логику. Все пути должны быть переведены на стандартизированные URIs вида `asset://project/id/type/name`.

### 4. REQUIRED REFACTORING (Рефакторинг)
*   **Внедрение S3**: Переписать работу с файлами на использование `BaseStorageProvider` (загрузка потоков байт в MinIO/S3 вместо вызова `open(local_path, "wb")`).

---

## SECTION 14 — FINAL ENGINEERING VERDICT (ИНЖЕНЕРНЫЙ ВЕРДИКТ)

### Оценка архитектуры: **8/10**
Архитектура RoomAI спроектирована очень чисто. Четкое разделение на провайдеры (Providers), оркестратор стадий (Pipeline Stage Executor), асинхронную очередь и DTO-границы соответствует enterprise-стандартам.

### Оценка кодовой базы (Production-Ready): **6/10**
Код готов к локальному тестированию и R&D, но содержит временные костыли (захардкоженный UUID проекта на фронтенде, локальные файловые пути вместо абстрактных URIs, эвристическое определение стен по координатам клика на холсте).

### Сильные решения:
1.  **Transformation Intelligence**: Отличная оркестрация параметров генерации на основе анализа геометрии и наполненности сцены. Это избавляет пользователя от необходимости крутить технические ползунки.
2.  **Смена контекстов VRAM**: Умная выгрузка неиспользуемых моделей в `ModelLifecycleManager`, позволяющая запускать тяжелые SDXL/SAM2/Depth пайплайны на одной потребительской видеокарте с 6 ГБ памяти.

### Слабые решения:
1.  **Локальные зависимости в DTO**: Использование абсолютных файловых путей Windows/Linux внутри бизнес-логики.
2.  **Эвристическое сегментирование поверхностей**: Отсутствие реальной нейросети сегментации стен/потолков (заменено на условное деление экрана по высоте клика).

### Что нужно исправить в первую очередь:
1.  Уйти от передачи абсолютных путей ОС в API-запросах, заменив их на логические UUID или относительные S3-ключи.
2.  Перевести базу данных с SQLite на PostgreSQL для поддержки конкурентных асинхронных сессий.
3.  Интегрировать полноценную модель сегментации интерьеров (например, OneFormer или специализированный тонко настраиваемый YOLOv8-seg для стен/пола/потолков) вместо координатных эвристик.
