# Архитектурное описание системы RoomAI (Local Test Engine)

RoomAI — это интерактивная AI-assisted платформа для редактирования интерьеров, спроектированная по модульной событийно-ориентированной архитектуре (Clean Architecture / Hexagonal Ports and Adapters). Локальная среда тестирования (Local Test Engine) служит для прототипирования бизнес-сценариев, ИИ-оркестрации, построения графов версий интерьера и монетизации подбора мебели.

---

## 1. Общее описание системы

Приложение RoomAI предоставляет пользователям инструменты для умного редактирования комнат по фотографиям:
- **Полный редизайн помещения** (изменение стиля, цветовой гаммы, мебели во всей комнате с сохранением или частичным изменением геометрии стен).
- **Точечное (локальное) редактирование** (удаление лишних предметов, перекраска элементов, замена мебели на основе текстового промпта).
- **Интерактивный выбор мебели** (автоматическое или кликовое выделение контуров объектов с помощью Segment Anything 2 и YOLOv8).
- **Интеллектуальный подбор товаров (RPIL)** (поиск похожих товаров в каталогах маркетплейсов по визуальному эмбеддингу CLIP, ранжирование с учетом предпочтений пользователя, IPS-дебиасинг, интеграция контекстных бандитов и динамическое внедрение рекламы/спонсируемых товаров).
- **Монетизация через партнерские сети** (генерация реферальных ссылок Admitad, обработка postback-уведомлений, раздельный учет кликов и конверсий).
- **Интерактивный контроль версий** (сохранение истории изменений в виде направленного ациклического графа (DAG) с возможностью Undo/Redo и переключения между версиями).

---

## 2. Макро-слои

Система разделена на несколько высокоуровневых слоев с четкими границами ответственности:

1. **Клиентский слой (Frontend & Mobile)**
   - **Web SPA**: Реализован на чистом Javascript (Vanilla JS) и HTML5/CSS3. Управляет интерактивным холстом ([CanvasEditor](file:///C:/Users/1/Desktop/roomai/frontend/js/editor/canvas_editor.js)), отображает выделения объектов с помощью SVG Overlay Layer (с Outer Glow фильтрами), взаимодействует с бэкендом через REST API и принимает прогресс генерации в реальном времени через Server-Sent Events (SSE).
   - **Mobile App**: Expo (React Native) приложение в папке `mobile/`, реализующее мобильный клиент (экран авторизации, загрузка картинок с камеры, редактор зон на мобильном экране).
2. **Слой API (External Interface / Entry Points)**
   - Реализован на FastAPI ([main.py](file:///C:/Users/1/Desktop/roomai/main.py)). Содержит контроллеры ([api/routes/](file:///C:/Users/1/Desktop/roomai/api/routes/)) и валидацию входящих запросов через Pydantic DTO ([api/dto/](file:///C:/Users/1/Desktop/roomai/api/dto/)). Поддерживает middleware для телеметрии, Yandex Cloud hardening (безопасность выполнения) и геометрической валидации координат кликов.
3. **Слой оркестрации задач (Pipeline Executor & Queue)**
   - **Task Queue**: Управляет асинхронным выполнением ресурсоемких задач. Реализует интерфейс [BaseTaskQueue](file:///C:/Users/1/Desktop/roomai/core/queue/manager.py) с поддержкой локальной очереди на `asyncio.Queue` или распределенной очереди Celery.
   - **Pipeline Executor**: Модуль [PipelineExecutor](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py) строит граф стадий выполнения задачи ([RuntimeJobGraph](file:///C:/Users/1/Desktop/roomai/core/pipeline/runtime_job_graph.py)) и последовательно делегирует работу обработчикам стадий ([core/pipeline/stages/](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/)). Стадии включают предобработку, парсинг промпта, карту глубин, наложение масок, генерацию (диффузия), постобработку, сохранение ассетов и обновление версий.
4. **Слой искусственного интеллекта и управления VRAM (AI & Resource Orchestration)**
   - **Model Lifecycle Manager**: Класс [ModelLifecycleManager](file:///C:/Users/1/Desktop/roomai/core/generation/lifecycle_manager.py) координирует выгрузку/загрузку моделей из VRAM. Resident-модели (YOLO) остаются в памяти, а крупные модели (SAM2, Depth Anything V2, SDXL) сменяют друг друга с вызовом `gc.collect()` и `torch.cuda.empty_cache()`.
   - **VRAM Orchestrator**: Класс [VRAMOrchestrator](file:///C:/Users/1/Desktop/roomai/core/generation/vram_orchestrator.py) динамически настраивает параметры инференса (float16/float32, CPU offloading, attention slicing, урезание разрешения при OOM) на основе доступной VRAM.
5. **Слой визуальной аналитики и подбора продуктов (Product Intelligence - RPIL)**
   - Класс [ProductIntelligenceService](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/manager.py) координирует:
     - Извлечение признаков (HuggingFace CLIP эмбеддинги).
     - Поиск по каталогу продукции с многокритериальным ранжированием (визуальное соответствие, близость цены, совпадение категорий).
     - Рекламную инжекцию (выбор спонсируемых товаров по величине ставки за клик и релевантности).
     - Адаптацию к поведению пользователя (обучение на кликах, покупках и игнорировании, IPS-дебиасинг для устранения Position Bias).
6. **Слой хранения данных (Storage & Adapters)**
   - База данных SQLite/PostgreSQL (определяется через [core/database/session.py](file:///C:/Users/1/Desktop/roomai/core/database/session.py)) и ORM-модели ([core/database/models.py](file:///C:/Users/1/Desktop/roomai/core/database/models.py)).
   - Менеджер файлов [AssetManager](file:///C:/Users/1/Desktop/roomai/core/storage/asset_manager.py) с поддержкой локальной файловой системы и интеграцией облачного хранилища S3/R2.

---

## 3. Карта бизнес-потоков (ветки)

### Поток 1: Интерактивное выделение объекта кликом (SAM2 Click Segmentation)
- **Описание**: Пользователь наводит курсор на холст и кликает, чтобы выделить предмет мебели для дальнейших правок.
- **Последовательность действий**:
  1. Клиент посылает координаты `(x, y)` на роут `POST /api/v1/sessions/{session_id}/click` (или `/select_object` / `/segment_image`).
  2. Роутер получает сессию из [SessionRepository](file:///C:/Users/1/Desktop/roomai/core/database/repositories/session_repository.py).
  3. Вызывается SAM-провайдер [SAMProvider](file:///C:/Users/1/Desktop/roomai/providers/vision/sam_provider.py), который строит бинарную растровую маску предмета.
  4. Полученная маска сохраняется локально/S3 как ассет сессии, ее путь пишется в `EditingSessionDB`.
  5. Слой `contours.py` запускает очистку маски [clean_mask](file:///C:/Users/1/Desktop/roomai/core/vision/contours.py#L30) (устранение шума, морфологические операции), извлекает внешний контур через `cv2.findContours` и сглаживает его по алгоритму Дугласа-Пекера и кубическими сплайнами Безье в [smooth_points_to_svg](file:///C:/Users/1/Desktop/roomai/core/vision/contours.py#L106).
  6. SVG-путь кэшируется во внутреннем словаре `_svg_path_cache` по MD5-хэшу маски.
  7. API возвращает маску (Base64/URL) и сглаженный SVG-путь (`svg_path`).
- **Внешние зависимости**: SAM2 (локальный инференс Hiera Tiny), OpenCV.
- **Входные данные**: `session_id`, координаты `(x, y)`, тип клика (foreground/background), `image_path`.
- **Выходные данные**: Маска (`mask_path`, `mask_base64`), превью-изображение (`preview_url`), SVG-контур (`svg_path`).

### Поток 2: Полный или локальный редизайн (Commit Session & Generation Pipeline)
- **Описание**: Пользователь отправляет запрос на генерацию изменений (например, "добавь скандинавский диван" или "сделай комнату в стиле лофт").
- **Последовательность действий**:
  1. Фронтенд вызывает `POST /api/v1/sessions/{session_id}/commit` с планом накопленных команд из истории сессии.
  2. Роут формирует `GenerationRequest` и создает асинхронную задачу в `TaskRepository`.
  3. Задача ставится в фоновую очередь `TaskQueue`. В базу пишется событие `OutboxEventDB` со статусом `pending`.
  4. Клиент открывает SSE-стрим по адресу `/api/v1/tasks/{task_id}/stream`.
  5. Фоновый воркер забирает задачу и запускает [PipelineExecutor](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py).
  6. Выполняются стадии:
     - **Preprocess**: [PreprocessStage](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/preprocess.py) скачивает файлы, переводит промпт с русского на английский через `OfflineTranslator` и запускает [TransformationIntelligence](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/transformation_intelligence.py) для автоматического расчета параметров генерации (strength, cfg, steps, выбор провайдера).
     - **Prompt Parse**: [PromptParseStage](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py) разбирает запрос с помощью LLM (Gemini/Ollama) или статического Fallback. Формирует финальный промпт, склеивая слои стиля, освещения и качества.
     - **Prepare Depth**: [PrepareDepthStage](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prepare_depth.py) (если требуется сохранить геометрию) строит карту глубин через `DepthProvider`.
     - **Mask Prepare**: [MaskPrepareStage](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) объединяет маску пользователя с масками защищаемых зон (окна, двери), полученными от YOLO/Gemini, и размывает края для плавного встраивания.
     - **Generation**: [GenerationStage](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) выгружает SAM/Depth, загружает SDXL (Juggernaut XL / Inpaint) в VRAM и выполняет диффузионный инференс. При падении памяти (CUDA OOM) срабатывает автоматический fallback с уменьшением разрешения до 384px.
     - **Postprocess**: Выполняется выравнивание света через IC-Light и цветокоррекция.
     - **Save Results & Create Version**: Результат пишется в хранилище, регистрируется в бд как `Asset` и `Version` проекта.
  7. По SSE передается статус выполнения на каждом шаге. Соединение закрывается.
- **Внешние зависимости**: LLM (OpenRouter/Ollama/Gemini), Depth-Anything V2, Stable Diffusion XL (Juggernaut), ControlNet.
- **Входные данные**: Исходное изображение, промпт, маска, пресет стиля, настройки геометрии.
- **Выходные данные**: Ссылка на новое сгенерированное изображение, метаданные генерации (seed, steps, CFG, латенты), ID созданной версии.

### Поток 3: Подбор товаров и сборка корзины (Product Matching & Composition)
- **Описание**: После генерации нового интерьера система распознает объекты мебели и предлагает пользователю реальные товары из каталога.
- **Последовательность действий**:
  1. Вызывается эндпоинт `POST /api/v1/products/match` (для одного объекта) или `/compose` (для всей комнаты).
  2. Метод `match_object` в [ProductIntelligenceService](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/manager.py) строит векторный профиль пользователя на основе его истории взаимодействия (клики/покупки) с использованием экспоненциального временного затухания в `build_user_embedding_profile`.
  3. Производится векторный поиск по базе каталога `CatalogItemDB` с вычислением косинусного расстояния между эмбеддингом изображения объекта и эмбеддингами товаров.
  4. Применяется модель ранжирования `ranking_v2`:
     - **IPS-дебиасинг**: Корректировка bias-позиции показа через IPS-веса.
     - **Exploration**: Начисление бонуса неопределенности UCB1 (Contextual Bandit) для "холодного старта" редких товаров.
     - **Diversity**: Применение Maximal Marginal Relevance (MMR) с параметром `lambda_diversity` для исключения выдачи одинаковых товаров.
  5. Внедряется нативная реклама рекламодателей через [inject_sponsored_items](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/sponsored.py#L92) (заменяются свободные слоты начиная со 2-й позиции товарами из активных рекламных кампаний `SponsorCampaignDB` с учетом максимальной ставки `bid_per_click` и ограничений по категориям).
  6. Все ссылки на маркетплейсы кодируются через [generate_affiliate_url](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/revenue.py#L11), преобразуя их в партнерские ссылки Admitad.
- **Внешние зависимости**: CLIP (локальный HuggingFace Transformers).
- **Входные данные**: UUID объекта, класс мебели, изображение, `session_id` (хэшируется в соль по стандарту 152-ФЗ), ценовой диапазон.
- **Выходные данные**: Список подобранных товаров, скоры соответствия, партнерские ссылки, распределение стилей.

### Поток 4: Обработка партнерских переходов и постбеков (Affiliate Monetization)
- **Описание**: Отслеживание кликов пользователей по товарам и фиксация начисленных комиссионных при покупках.
- **Последовательность действий**:
  1. Когда пользователь кликает по товару в UI, он перенаправляется на `GET /api/v1/affiliate/click/{product_id}`.
  2. Эндпоинт проверяет уникальность клика через Redis (по ключу `click_dedup:{user_id}:{product_id}`) или через SQLite `ClickDedupDB`.
  3. Если клик уникальный, создается запись о клике в `AnalyticsEventDB` and `ClickDedupDB` с генерацией сквозного `trace_id`.
  4. Ссылка товара дополняется меткой `subid={trace_id}` и возвращается в виде `302 Redirect`.
  5. При совершении покупки партнерская сеть (Admitad) присылает уведомление на `POST /api/v1/affiliate/postback`.
  6. Бэкенд проверяет валидность заголовка `X-Postback-Token`, находит запись клика по `subid` в `AnalyticsEventDB`, проверяет окно атрибуции (30 дней) и диапазон комиссии.
  7. Обновляется статус конверсии в `AffiliateConversionDB` и инкрементируется статистика доходности в `ProductRevenueStatisticsDB` (CTR, CVR, EPC, общая выручка).
- **Внешние зависимости**: Redis (для кэширования дедупликации кликов), Admitad API.
- **Входные данные**: `product_id`, `user_id`, параметры postback (сумма заказа, размер комиссии, статус).
- **Выходные данные**: Перенаправление на целевую страницу / статус сохранения транзакции.

---

## 4. Компоненты и модули

```
                                  [ main.py (FastAPI App) ]
                                              |
                   +--------------------------+--------------------------+
                   |                          |                          |
             [ api/routes/ ]            [ core/queue/ ]         [ core/database/ ]
             - sessions.py              - manager.py            - models.py (ORM)
             - vision.py                - outbox_processor.py   - repository.py
             - tasks.py
             - affiliate.py                   |
                   |                          |
                   +--------------------------+
                                              |
                                   [ core/pipeline/ ]
                                   - executor.py (PipelineExecutor)
                                   - runtime_job_graph.py
                                   - stages/
                                     * preprocess.py
                                     * prepare_depth.py
                                     * mask_prepare.py
                                     * generation_stage.py
                                              |
                                              v
                                  [ core/generation/ ]
                                  - lifecycle_manager.py
                                  - vram_orchestrator.py
                                              |
                        +---------------------+---------------------+
                        |                     |                     |
               [ providers/vision/ ]  [ providers/generation/ ] [ core/product_intelligence/ ]
               - sam_provider.py      - diffusers_provider.py   - manager.py (RPIL)
               - depth_provider.py    - controlnet_provider.py  - ranking_v2.py
               - style_provider.py                              - sponsored.py
```

### Слой API и валидации
- [main.py](file:///C:/Users/1/Desktop/roomai/main.py) — Настройка жизненного цикла приложения (`lifespan`), регистрация ИИ-провайдеров, инициализация базы данных, подключение обработчиков ошибок и CORS.
- [sessions.py](file:///C:/Users/1/Desktop/roomai/api/routes/sessions.py) — Управление интерактивными сессиями редактирования. Основные методы: `create_session`, `register_click`, `select_object`, `execute_command`, `undo_last_action`, `commit_session`.
- [vision.py](file:///C:/Users/1/Desktop/roomai/api/routes/vision.py) — Эндпоинты для компьютерного зрения. Методы: `analyze_scene` (SceneAnalyzer), `detect_objects` (YOLO), `select_object` (SAM2), `segment_surface` (SegFormer).
- [tasks.py](file:///C:/Users/1/Desktop/roomai/api/routes/tasks.py) — Создание, мониторинг и SSE-стриминг хода генерации. Метод `stream_task_events` считывает изменения статусов воркера.

### Слой оркестрации генерации (Core Pipeline)
- [PipelineExecutor](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py) — Отвечает за транзакционное выполнение стадий генерации. Метод `execute()` инициализирует граф задач `RuntimeJobGraph` и последовательно вызывает `get_stage_handler(stage).run()`.
- [TransformationIntelligence](file:///C:/Users/1/Desktop/roomai/core/scene_analysis/transformation_intelligence.py) — "Экспертный мозг" системы. Оценивает сложность изображения, плотность мебели (на основе YOLO детекций), парсит намерения пользователя через LLM или правила-fallback'и и выставляет коэффициенты (strength, cfg, steps) для Stable Diffusion.
- [ModelLifecycleManager](file:///C:/Users/1/Desktop/roomai/core/generation/lifecycle_manager.py) — Синхронизирует память GPU. Метод `prepare_for(context_name)` выгружает неактивные модели (SAM/Depth/SD), вызывая сборщик мусора, гарантируя работу пайплайна в пределах 6GB VRAM.

### Слой Product Intelligence (RPIL)
- [ProductIntelligenceService](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/manager.py) — Сервис-фасад для товарного слоя. Связывает детекции с визуальным поиском CLIP, ранжированием в `ranking_v2` и постобработкой ссылок.
- [ranking_v2.py](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/ranking_v2.py) — Математическое ядро рекомендаций. Содержит логику IPS-дебиасинга, контекстных бандитов UCB1, косинусного сходства эмбеддингов и MMR-диверсификации выдачи.
- [sponsored.py](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/sponsored.py) — Модуль рекламной интеграции. Фильтрует спонсируемые товары по порогам визуальной схожести (visual >= 0.55 в продакшене) и стилевого соответствия (style >= 0.60), рассчитывает аукционный скор на основе ставок и подмешивает товары в выдачу.

### Слой обработки изображений и масок
- [contours.py](file:///C:/Users/1/Desktop/roomai/core/vision/contours.py) — Векторный модуль. Очищает бинарные маски SAM от шума (компоненты < 150px), упрощает вершины полигона по Дугласу-Пекеру (`epsilon = 0.0015 * perimeter`) и строит сглаженный SVG-путь по формулам кубического Безье (`tension = 0.25`).

---

## 5. Внешние интеграции

Система подготовлена к интеграции со следующими внешними сервисами:

1. **OpenRouter API** (или прямое обращение к LLM провайдерам Gemini/Ollama):
   - **Запрос**: `/v1/chat/completions` (с передачей JSON схемы разбора промпта).
   - **Назначение**: Структурирование намерений пользователя в `TransformationIntelligence` и улучшение промпта (Prompt Enhancement).
2. **Fal.ai / AI Horde**:
   - **Запрос**: Облачные API для инференса моделей SDXL.
   - **Назначение**: Резервный или основной генерационный движок при отключенной локальной видеокарте.
3. **RuStore Billing API**:
   - **Запрос**: Проверка токена чека покупки по схеме `https://public-api.rustore.ru/public/payments/v1/subscriptions/{subscription_id}`.
   - **Назначение**: Валидация мобильных Pro-подписок.
4. **Admitad Affiliate Network**:
   - **Запрос**: Перенаправление на реферальные трекинговые ссылки с `subid` и прием входящих Postback вебхуков для сверки конверсий.

---

## 6. Модели данных

### Реляционная база данных (SQLite / PostgreSQL)
Основные таблицы, задействованные в бизнес-логике:
- **`projects`**: Хранит проекты пользователей (id, name, created_at).
- **`tasks`**: Задачи на генерацию (id, status, current_stage, payload, result, error, worker_id, lease_expires_at).
- **`assets`**: Файлы-артефакты генераций (id, task_id, type, path, metadata_json).
- **`versions`**: Дерево версий интерьера (id, project_id, task_id, parent_id, version_number, scene_state).
- **`editing_sessions`**: Интерактивная сессия редактора (id, project_id, selected_object_id, temporary_masks, pending_operations, scene_state_hash, generation_epoch, active_graph).
- **`session_history`**: Дельты изменений сессии для Undo/Redo (id, session_id, revision_id, delta_json).
- **`catalog_items`**: Товары маркетплейсов (product_id, title, category, price, attributes, embedding, source).
- **`sponsor_campaigns`**: Рекламные кампании партнеров (campaign_id, partner_name, category_target, bid_per_click, priority_weight, status).
- **`sponsor_products`**: Продукты, привязанные к кампаниям (campaign_id, product_id, boosted_score).
- **`affiliate_products`**: Товары партнерской сети (id, price, tracking_link, marketplace, commission).
- **`affiliate_conversions`**: Конверсии по покупкам из Admitad (order_id, click_id, user_id, amount, commission, status).
- **`product_revenue_statistics`**: Статистика эффективности товаров (product_id, total_impressions, total_clicks, total_conversions, total_revenue, ctr, cvr, epc).
- **`outbox_events`**: Таблица транзакционного Outbox для надежной отправки системных событий (id, event_type, payload, status).

### Примеры DTO (Data Transfer Objects)
- **`GenerationRequest`** (JSON-запрос генерации):
  ```json
  {
    "project_id": "uuid",
    "parent_version_id": "uuid-null",
    "prompt": "сделай комнату светлее",
    "image_path": "asset://...",
    "mask_path": "asset://...",
    "scene_state_hash": "hash_str",
    "generation_epoch": 2,
    "user_id": "user_hash_str"
  }
  ```
- **`InteractiveSegmentResponse`** (Выделение объекта):
  ```json
  {
    "object_id": "custom_object_123",
    "mask_path": "/data/masks/sam_xxx.png",
    "mask_base64": "...",
    "bbox": [10.2, 20.5, 45.1, 60.8],
    "suggested_operations": ["replace", "recolor", "remove"],
    "color_hex": "#2c3e50",
    "svg_path": "M 10 20 C 15 25, 30 35, 45 60 Z"
  }
  ```

---

## 7. Архитектурные графы и схемы взаимодействия (Mermaid)

Ниже приведены 7 детальных архитектурных графов, построенных на основе судебно-технического анализа кодовой базы RoomAI.

### 1. Граф зависимостей модулей бэкенда (Backend Module Dependency Graph)

```mermaid
graph TD
    main[main.py: FastAPI App] --> routes[api/routes/]
    routes --> sessions_r[sessions.py]
    routes --> tasks_r[tasks.py]
    routes --> vision_r[vision.py]
    routes --> affiliate_r[affiliate.py]
    routes --> admin_r[admin.py]
    routes --> mobile_r[mobile.py]
    
    sessions_r --> models[core/database/models.py]
    sessions_r --> repo[core/database/repository.py]
    sessions_r --> cache[core/cache/service.py]
    
    tasks_r --> queue[core/queue/manager.py]
    tasks_r --> models
    
    vision_r --> ti[core/scene_analysis/transformation_intelligence.py]
    vision_r --> sam[providers/vision/sam_provider.py]
    vision_r --> yolo[providers/vision/yolo_provider.py]
    
    executor[core/pipeline/executor.py] --> job_graph[core/pipeline/runtime_job_graph.py]
    executor --> stages[core/pipeline/stages/]
    executor --> lifecycle[core/generation/lifecycle_manager.py]
    
    stages --> gen_stage[generation_stage.py]
    gen_stage --> diffusers[providers/generation/diffusers_provider.py]
    gen_stage --> vram[core/generation/vram_orchestrator.py]
    
    pi[core/product_intelligence/manager.py] --> ranking[ranking_v2.py]
    pi --> sponsored[sponsored.py]
    pi --> revenue[revenue.py]
```

### 2. Граф вызовов при обработке запроса на генерацию (Call Graph)

```mermaid
sequenceDiagram
    autonumber
    actor User as Пользователь (Клиент)
    participant API as FastAPI (routes/sessions)
    participant DB as СУБД (SQLite/PG)
    participant Outbox as Outbox Processor
    participant Queue as Task Queue (Celery/AsyncIO)
    participant Exec as Pipeline Executor
    participant GPU as ML Models (GPU/VRAM)

    User->>API: POST /api/v1/sessions/{id}/commit (user_id, prompt)
    API->>DB: select with_for_update UserSubscriptionDB
    DB-->>API: sub
    API->>DB: update balance (free_generations_left -= 1)
    API->>DB: insert TaskDB (status=pending)
    API->>DB: insert OutboxEventDB (event_type=TASK_ENQUEUE)
    API->>DB: commit transaction
    API-->>User: TaskDTO (202 Accepted)
    
    loop Outbox Poll (every 0.5s)
        Outbox->>DB: select pending OutboxEventDB
        DB-->>Outbox: events
        Outbox->>Queue: enqueue(task_id)
        Outbox->>DB: update OutboxEventDB (status=processed)
    end

    Queue->>Exec: execute_pipeline_task(task_id)
    Exec->>DB: select with_for_update TaskDB (verify status is pending)
    DB-->>Exec: task
    Exec->>DB: update TaskDB (status=processing)
    
    Exec->>GPU: PreprocessStage (Transformation Intelligence, Translate)
    Exec->>GPU: PromptParseStage (Ollama/OpenRouter API key)
    Exec->>GPU: PrepareDepthStage (Depth-Anything V2)
    Exec->>GPU: MaskPrepareStage (MaskBuilder)
    Exec->>GPU: GenerationStage (unload SAM/Depth -> load SDXL)
    GPU-->>Exec: raw_result_image
    Exec->>GPU: PostprocessStage (IC-Light, Compositor)
    
    Exec->>DB: insert AssetDB & VersionDB
    Exec->>DB: update TaskDB (status=completed)
    Exec->>DB: commit transaction
    
    Note over User, API: SSE client reads status events via stream_task_events()
```

### 3. Граф потоков данных (Data Flow Graph)

```mermaid
graph LR
    subgraph Input [Входные данные]
        I_img[image_path]
        I_prompt[prompt]
        I_mask[mask_path]
        I_preset[preset]
    end

    subgraph Preprocess [Предобработка]
        transl[OfflineTranslator]
        ti[TransformationIntelligence]
    end

    I_prompt --> transl --> translated_prompt[translated_prompt]
    I_img --> ti --> ml_params[ml_params: strength, cfg, steps]

    subgraph Parsing [Парсинг промпта]
        llm[LLM / OpenRouter]
    end

    translated_prompt & I_preset --> llm --> composed_prompt[composed_prompt]

    subgraph Vision_Pipeline [Vision & Geometry]
        depth[DepthProvider]
        mask_b[MaskBuilder]
    end

    I_img --> depth --> depth_map[depth_map_path]
    I_mask --> mask_b --> final_mask[final_mask_path]

    subgraph Generation [Генерация на GPU]
        sdxl[DiffusersProvider]
    end

    I_img & final_mask & composed_prompt & ml_params & depth_map --> sdxl --> raw_img[raw_result_path]

    subgraph Postprocess [Постобработка]
        ic[IC-Light Relighting]
        comp[Compositor]
    end

    raw_img & I_img & final_mask --> ic & comp --> final_img[final_result_path]

    subgraph Storage [Сохранение]
        am[AssetManager]
        db[Database]
    end

    final_img --> am --> asset[AssetDB & VersionDB]
```

### 4. Граф маршрутизации событий (Event Flow Graph)

```mermaid
graph TD
    routes[FastAPI Routes] -->|db.add| outbox_db[(outbox_events table)]
    exec[PipelineExecutor] -->|emit_event| dispatcher[EventDispatcher]
    worker[Celery / Local Worker] -->|emit_event| dispatcher
    
    outbox_proc[OutboxProcessor] -->|read| outbox_db
    outbox_proc -->|publish| bus[EventBus: InMemory / PostgreSQL / Redis]
    
    bus -->|subscribe| sse[SSE stream_task_events]
    bus -->|subscribe| analytics[AnalyticsEventListener]
    
    sse -->|HTTP SSE| client[Frontend Client]
```

### 5. Граф жизненного цикла фоновых задач (Queue Flow Graph)

```mermaid
graph TD
    client[Frontend / Mobile Client] -->|POST /commit| routes[FastAPI Routes]
    routes -->|create task status: pending| db[(Database)]
    routes -->|insert Outbox TASK_ENQUEUE| db
    
    outbox[OutboxProcessor] -->|read pending events| db
    outbox -->|enqueue| queue[BaseTaskQueue]
    
    subgraph TaskQueue [Task Queue Lifecycle]
        queue -->|local asyncio.Queue / Celery| worker[Worker Thread / Process]
        worker -->|lease task| db
        worker -->|execute| exec[Pipeline Executor]
        
        exec -->|status: processing| db
        exec -->|completed / failed| db
        
        cancel_route[POST /tasks/cancel] -->|status: cancelled| db
        exec -->|check cancel before stage| cancel_check{Cancelled?}
        cancel_check -->|Yes| abort[Abort Generation]
    end
    
    orphan_task[recover_orphaned_tasks] -->|check lease_expires_at > 15m| db
    orphan_task -->|force status: failed| db
    orphan_task -->|refund credits| db
```

### 6. Граф финансовых транзакций и списаний (Billing Flow Graph)

```mermaid
graph TD
    subgraph Purchase [RuStore Покупка]
        mobile[POST /billing/verify] -->|purchase_token| rustore{RuStore Validation}
        rustore -->|Valid| db_buy[is_pro=1, free_generations_left += 1000]
        rustore -->|Invalid| err_403[HTTP 403 Forbidden]
    end
    
    subgraph Charge [Списание за генерацию]
        commit[POST /sessions/commit] -->|get_or_create_subscription| db_sub[(user_subscriptions table)]
        db_sub -->|pessimistic lock with_for_update| lock_check{Balance > 0?}
        lock_check -->|Yes| sub_dec[free_generations_left -= 1]
        lock_check -->|No| err_402[HTTP 402 Payment Required]
    end
    
    subgraph Refund [Возврат при сбое]
        failure[Pipeline Failure / Task Timeout] -->|_refund_credit_if_needed| db_sub
        db_sub -->|with_for_update| sub_inc[free_generations_left += 1]
    end
    
    subgraph Cache [Инвалидация кэша]
        db_buy -->|invalidate| cache_del[MemoryCache.delete user_sub:id]
        sub_dec -->|invalidate| cache_del
        sub_inc -->|invalidate| cache_del
    end
```

### 7. Граф состояний фронтенда (Frontend State Graph)

```mermaid
stateDiagram-v2
    [*] --> Idle: Открытие приложения RoomAI
    
    state Idle {
        [*] --> EmptyState: Нет загруженных проектов
        EmptyState --> Uploading: Пользователь загружает фото комнаты
    }
    
    state Uploading {
        [*] --> ImageUpload
        ImageUpload --> SceneAnalysis: POST /vision/analyze_scene
    }
    
    SceneAnalysis --> InteractiveEditor: Успешный анализ (видны инструменты)
    
    state InteractiveEditor {
        [*] --> CanvasView: Отображение фото
        CanvasView --> ObjectSelection: Клик по объекту (POST /sessions/click)
        ObjectSelection --> SVG_Overlay: Извлечение сглаженного SVG контура
        SVG_Overlay --> SuggesedOps: Выделен (Outer Glow, Inner Fill)
        SuggesedOps --> CommandAdded: Выбрана операция (replace/remove/recolor)
        CommandAdded --> CanvasView: Undo / Новое выделение
    }
    
    InteractiveEditor --> GenerationOverlay: Нажатие "Применить" (POST /sessions/commit)
    
    state GenerationOverlay {
        [*] --> SSE_Connect: Подключение SSE /tasks/{id}/stream
        SSE_Connect --> ProgressBar: Обновление current_stage (0% - 100%)
        ProgressBar --> CancelTask: Нажатие кнопки "Отмена" (POST /tasks/cancel)
    end
    
    CancelTask --> InteractiveEditor: Сброс loading: false
    
    GenerationOverlay --> ResultView: Статус completed (получен новый URL)
    GenerationOverlay --> ErrorState: Статус failed / SSE error (показ alert)
    
    ErrorState --> InteractiveEditor: Сброс loading: false
    
    state ResultView {
        [*] --> CompareSlider: Слайдер сравнения До/После
        CompareSlider --> VersionTimeline: Просмотр ленты версий (Undo/Redo)
        VersionTimeline --> ShoppingList: Просмотр подобранных товаров (MMR, sponsored)
        ShoppingList --> AffiliateRedirect: Клик по товару (GET /affiliate/click)
    }
    
    ResultView --> InteractiveEditor: Редактировать текущий результат
```

---

## 8. Заметки по инфраструктуре

### Хранение файлов и ассетов
- Все загружаемые изображения, промежуточные маски, карты глубин и результаты диффузии управляются классом [AssetManager](file:///C:/Users/1/Desktop/roomai/core/storage/asset_manager.py).
- Локальный путь по умолчанию: `./data/` (разделен на `projects`, `masks`, `results`, `references`).
- Бэкенд и воркер поддерживают S3-адаптер (`S3StorageProvider`), который позволяет автоматически загружать файлы в облачные хранилища (AWS S3, Yandex Object Storage) при переключении конфигурации.

### Кэширование
- **MemoryCache**: Встроенный кэш в оперативной памяти бэкенда для быстрых ответов (например, списка поддерживаемых стилей, конфигураций гео-зон).
- **In-memory SVG Cache**: Локальный кэш SVG-контуров в модуле [contours.py](file:///C:/Users/1/Desktop/roomai/core/vision/contours.py) предотвращает повторное вычисление контуров по одной и той же бинарной маске при частых запросах.

- **Crash Recovery**: Модуль [crash_recovery.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/crash_recovery.py) на старте приложения сканирует незавершенные задачи (со статусом `processing`) и восстанавливает их выполнение с последнего сохраненного чекпоинта (например, `MASKS_READY`, `INPAINT_COMPLETE`).

---

## 9. Аудит надежности архитектуры (Launch Gate Mode)

Ниже приведены реальные технические риски, обнаруженные в ходе аудита исходного кода системы.

### RISK-1

**SEVERITY**: CRITICAL

**DOMAIN**: Concurrency / Billing / MemoryCache

**STATUS**: UNSAFE

**CODE PATH**:
- [mobile.py](file:///C:/Users/1/Desktop/roomai/api/routes/mobile.py) (`verify_rustore_purchase` L910-992)
- [executor.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py) (`_refund_credit_if_needed` L300-355)
- [manager.py](file:///C:/Users/1/Desktop/roomai/core/queue/manager.py) (`_recover_orphaned_tasks` L263-335)

**EXECUTION TRACE**:
1. Пользователь совершает покупку подписки PRO на мобильном устройстве.
2. Мобильный бэкенд вызывает `/billing/verify`. Покупка подтверждается, поле `is_pro` выставляется в `1`, а баланс `free_generations_left` увеличивается на 1000. Изменения фиксируются в БД.
3. Однако метод `/billing/verify` **не очищает кэш** `user_sub:{user_id}` в `MemoryCache`.
4. В течение следующих 5 минут (пока действует TTL кэша) любой запрос на создание новой задачи (`create_task`) будет обращаться к кэшу в `get_or_create_subscription` и получать старый статус пользователя: `is_pro = 0` и `free_generations_left = 0` (или другое старое значение).
5. Пользователь сразу же после покупки пытается запустить генерацию, но API блокирует его с ошибкой `402 Payment Required`.
6. Аналогично, при автоматическом возврате средств (рефанде) в `PipelineExecutor._refund_credit_if_needed` и `TaskQueue._recover_orphaned_tasks` происходит обновление `free_generations_left` в БД, но кэш не инвалидируется, из-за чего пользователь не видит возвращенные кредиты в UI и блокируется.

**BUSINESS IMPACT**:
Пользователи, совершившие реальные платежи, не могут воспользоваться купленными генерациями в течение 5 минут. Это приведет к лавине негативных отзывов, жалобам в поддержку и рефандам.

**CAN USER LOSE MONEY**: NO

**CAN COMPANY LOSE MONEY**: YES (затраты на обработку возвратов, репутационный ущерб)

**CAN TASK BE LOST**: NO

**CAN DATA BE CORRUPTED**: NO

**FIX**:
Добавить вызов инвалидации кэша `await MemoryCache.get_instance().delete(f"user_sub:{user_id}")` во все места возврата и начисления баланса:
- В `verify_rustore_purchase` в [mobile.py](file:///C:/Users/1/Desktop/roomai/api/routes/mobile.py) после коммита.
- В `_refund_credit_if_needed` в [executor.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py).
- В `_recover_orphaned_tasks` в [manager.py](file:///C:/Users/1/Desktop/roomai/core/queue/manager.py).

**MVP IMPACT**: 1 час разработки.

---

### RISK-2

**SEVERITY**: CRITICAL

**DOMAIN**: Concurrency / Billing

**STATUS**: UNSAFE

**CODE PATH**:
- [tasks.py](file:///C:/Users/1/Desktop/roomai/api/routes/tasks.py) (`create_task` L248-451)
- [mobile.py](file:///C:/Users/1/Desktop/roomai/api/routes/mobile.py) (`get_or_create_subscription` L172-239)

**EXECUTION TRACE**:
1. Пользователь вызывает `create_task`. Бэкенд вызывает `get_or_create_subscription`.
2. Если подписка закэширована в `MemoryCache` со значением `free_generations_left = 3`, этот объект извлекается, инстанцируется и мержится в сессию через `db.merge(sub)`. Теперь сессия отслеживает этот объект.
3. В `create_task` проверяется, что PRO-подписка пользователя истекла, и в сессии выставляется `sub.is_pro = 0`, после чего вызывается `db.add(sub)`. Объект становится помеченным как *dirty* (грязный) в контексте SQLAlchemy.
4. Затем бэкенд выполняет bulk-апдейт списания кредита через `db.execute(billing_stmt)` непосредственно в базе данных (баланс в БД уменьшается с 3 до 2).
5. При вызове `await db.commit()` SQLAlchemy выполняет автоматический flush грязных объектов. Поскольку инстанс `sub` в памяти сессии все еще содержит старое считанное из кэша значение `free_generations_left = 3`, SQLAlchemy генерирует полный UPDATE-запрос для всей строки:
   `UPDATE user_subscriptions SET is_pro=0, free_generations_left=3 WHERE user_id = ...`
6. Этот запрос перезаписывает результат bulk-апдейта, сбрасывая количество кредитов обратно на 3. Пользователь получает бесплатную генерацию.
7. В обратном сценарии (если в кэше лежало значение 0, а в БД было 3), flush перезапишет базу нулем, и пользователь мгновенно потеряет все оставшиеся кредиты.

**BUSINESS IMPACT**:
Утечка денег (бесплатные генерации без списания кредитов) или необоснованное обнуление баланса пользователей при окончании действия PRO-подписки.

**CAN USER LOSE MONEY**: YES (при обнулении баланса)

**CAN COMPANY LOSE MONEY**: YES (при бесконечных бесплатных генерациях)

**CAN TASK BE LOST**: NO

**CAN DATA BE CORRUPTED**: YES (баланс пользователя повреждается)

**FIX**:
Вместо bulk `update` в `create_task` использовать явную блокировку `with_for_update()` для получения свежего состояния подписки из БД и декремента в коде, аналогично тому, как это сделано в `edit_task`:
```python
stmt = select(UserSubscriptionDB).where(UserSubscriptionDB.user_id == payload.user_id).with_for_update()
res = await db.execute(stmt)
sub = res.scalars().first()
if not sub or sub.free_generations_left <= 0:
    raise HTTPException(...)
sub.free_generations_left -= 1
db.add(sub)
```

**MVP IMPACT**: 1.5 часа разработки.

---

### RISK-3

**SEVERITY**: HIGH

**DOMAIN**: Task Processing / Concurrency / Billing

**STATUS**: PARTIALLY SAFE

**CODE PATH**:
- [executor.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py) (`execute` L32-57)
- [manager.py](file:///C:/Users/1/Desktop/roomai/core/queue/manager.py) (`_recover_orphaned_tasks` L263-335)

**EXECUTION TRACE**:
1. Задача на генерацию зависает в очереди Celery или брокер теряет связь.
2. Проходит 15 минут, периодическая задача `recover_orphaned_tasks` находит эту задачу в статусе `pending`, переводит её статус в `failed` с ошибкой "Task pending timeout", возвращает пользователю списанный кредит в БД и коммитит транзакцию.
3. Брокер восстанавливает работу, и свободный Celery-воркер забирает задачу `execute_pipeline_task` из очереди.
4. Воркер запускает `PipelineExecutor.execute()`.
5. Метод делает `select(DBTask).where(...).with_for_update()` и проверяет статус задачи в БД:
   ```python
   if db_task.status == "cancelled":
       return
   if db_task.status in ("processing", "completed"):
       return
   ```
6. Поскольку статус задачи в БД сейчас равен `"failed"` (из-за шага 2), эта проверка **успешно проходится**.
7. Воркер переводит статус обратно в `"processing"`, запускает ресурсоемкую генерацию на GPU (20-30 секунд инференса) и успешно доводит её до статуса `"completed"`.
8. Пользователь получает готовое сгенерированное изображение, но кредит за эту генерацию ему уже был возвращен на шаге 2.

**BUSINESS IMPACT**:
Утечка вычислительных мощностей GPU. Пользователь получает бесплатные генерации на сбойных тасках.

**CAN USER LOSE MONEY**: NO

**CAN COMPANY LOSE MONEY**: YES (оплата холостого инференса на GPU)

**CAN TASK BE LOST**: NO

**CAN DATA BE CORRUPTED**: YES (нарушается консистентность истории таски: pending -> failed -> processing -> completed)

**FIX**:
Запретить запуск задач, которые вышли из статуса `pending`. В `PipelineExecutor.execute()` изменить проверку:
```python
if db_task.status != "pending":
    logger.warning(f"Task {task.id} is in status '{db_task.status}', expected 'pending'. Skipping.")
    return
```

**MVP IMPACT**: 30 минут разработки.

---

### RISK-4

**SEVERITY**: CRITICAL

**DOMAIN**: Outbox / Concurrency / Infrastructure

**STATUS**: UNSAFE

**CODE PATH**:
- [outbox_processor.py](file:///C:/Users/1/Desktop/roomai/core/queue/outbox_processor.py) (`process_events` L109-123, L137-152)

**EXECUTION TRACE**:
1. Outbox-процессор раз в 0.5с считывает пачку pending-событий из базы данных.
2. При попытке отправить задачу в очередь Celery (или локальную `asyncio.Queue`) происходит сбой (например, перегрузка Redis / таймаут брокера).
3. Код перехватывает исключение, открывает транзакцию `fail_session` и блокирует строку события в БД через `with_for_update()`.
4. Внутри этого блока, **удерживая блокировку строки в базе данных**, outbox-процессор рассчитывает время экспоненциального бэкаффа и засыпает:
   `await asyncio.sleep(sleep_time)` (время сна может достигать 15 секунд).
5. Поскольку outbox-процессор работает в один поток на один инстанс API, весь цикл `process_events` полностью приостанавливается на 15 секунд.
6. В течение этих 15 секунд ни одна новая задача (даже от других пользователей) не может быть отправлена в Celery-очередь, так как outbox-процессор спит.
7. Более того, удержание транзакции с блокировкой `FOR UPDATE` в течение 15 секунд забивает пул соединений к базе данных и блокирует очистку строк СУБД.

**BUSINESS IMPACT**:
Полная остановка прохождения задач у всех пользователей приложения при возникновении хотя бы одной ошибки сети с брокером. Время ожидания запуска задачи возрастает до недопустимого.

**CAN USER LOSE MONEY**: NO

**CAN COMPANY LOSE MONEY**: YES (потеря платящих пользователей из-за зависания сервиса)

**CAN TASK BE LOST**: YES (при накоплении таймаутов соединений к БД)

**CAN DATA BE CORRUPTED**: NO

**FIX**:
Категорически запрещено вызывать `asyncio.sleep` внутри открытых транзакций баз данных. Необходимо изменить логику: при ошибке обновлять в БД время следующей попытки запуска (`next_retry_at` в `OutboxEventDB`) и статус `pending`, завершать транзакцию, а при выборке событий делать фильтр: `.where(OutboxEventDB.next_retry_at <= datetime.utcnow())`.

**MVP IMPACT**: 3 часа разработки.

---

### RISK-5

**SEVERITY**: MEDIUM

**DOMAIN**: Product Intelligence

**STATUS**: UNSAFE

**CODE PATH**:
- [sponsored.py](file:///C:/Users/1/Desktop/roomai/core/product_intelligence/sponsored.py) (`inject_sponsored_items` L137-143)

**EXECUTION TRACE**:
1. Система подбора продуктов RPIL производит ранжирование мебели для выдачи.
2. Вызывается `inject_sponsored_items` для подмешивания рекламы.
3. Проверяется режим работы:
   ```python
   is_prod = get_config().get("app.environment") == "production"
   ```
4. В конфигурационном файле `config.yaml` и во всем проекте используется ключ `app.env` (а не `app.environment`). Соответственно, `get_config().get("app.environment")` возвращает `None`.
5. Переменная `is_prod` всегда оценивается как `False` (даже на pre-production и production серверах).
6. Из-за этого пороги фильтрации релевантности рекламы снижаются до уровня разработки: `min_visual = 0.30` вместо `0.55`, и `min_style = 0.30` вместо `0.60`.
7. Рекламодатели получают возможность внедрять в сгенерированные комнаты пользователей мебель с критически низкой схожестью (30%).

**BUSINESS IMPACT**:
Пользователям будут рекомендоваться совершенно неподходящие по стилю и форме рекламные товары (например, классический шкаф вместо хай-тек тумбы), что разрушает ценность AI-редизайна и снижает кликабельность (CTR) рекламы.

**CAN USER LOSE MONEY**: NO

**CAN COMPANY LOSE MONEY**: YES (падение конверсий рекламных кликов)

**CAN TASK BE LOST**: NO

**CAN DATA BE CORRUPTED**: NO

**FIX**:
Заменить `app.environment` на `app.env` в `sponsored.py`:
`is_prod = get_config().get("app.env") == "production"`

**MVP IMPACT**: 10 минут разработки.

---

## ФИНАЛЬНЫЙ ВЕРДИКТ

**NOT SAFE FOR MVP**

Блокирующими для запуска являются риски **RISK-1**, **RISK-2** и **RISK-4**. Они приводят к непосредственным сбоям в биллинге (потеря или начисление лишних кредитов, блокировка платящих пользователей) и зависанию всей очереди обработки задач. Запуск в текущем состоянии невозможен. Все описанные исправления точечны, не требуют переписывания архитектуры и суммарно занимают около 7 часов разработки.

