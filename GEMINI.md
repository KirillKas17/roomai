# Project Gemini: roomai (Local Test Engine)

# GEMINI.md
# RoomAI Local Test Engine — Master Development Contract

Версия: 1.1  
Статус: ACTIVE  
Последнее обновление: 2026-05

---

# 0. НАЗНАЧЕНИЕ ДОКУМЕНТА

Этот файл является ГЛАВНЫМ ИСТОЧНИКОМ ПРАВДЫ для всего проекта RoomAI.

Gemini CLI ОБЯЗАН:
- всегда следовать этому документу;
- не нарушать архитектурные контракты;
- не придумывать альтернативные паттерны без запроса;
- соблюдать структуру проекта;
- соблюдать provider abstraction;
- соблюдать код-стиль;
- поддерживать единообразие проекта;
- обновлять статус реализации.

Этот проект НЕ является быстрым прототипом.

Это долгосрочная AI-first архитектура,
которая:
- сначала работает локально;
- затем переносится в облако;
- затем адаптируется под mobile.

---

# 1. ВИДЕНИЕ ПРОЕКТА

RoomAI — AI-assisted платформа для редактирования интерьеров.

Основной пользовательский сценарий:
- пользователь загружает фото комнаты;
- выделяет зоны;
- пишет запрос;
- AI выполняет controllable editing;
- пользователь делает итеративные правки;
- система сохраняет версии;
- позже возможен 2D/3D просмотр.

Текущий репозиторий — ЛОКАЛЬНАЯ R&D СРЕДА.

Её цель:
- тестирование бизнес-логики;
- тестирование UX;
- тестирование AI orchestration;
- тестирование пайплайнов;
- тестирование пользовательских сценариев.

---

# 1.1 PRODUCTION AI ARCHITECTURE

RoomAI использует **Cloud-First AI Architecture** для Production-контура.

- **Production Inference:** Выполняется исключительно через облачных провайдеров (OpenAI, Gemini, Replicate, Fal, OpenRouter и др.).
- **Local Providers:** (Ollama, LocalBasicProvider, локальный CLIP/SAM/Diffusion) предназначены **только** для разработки, тестирования, CI/CD и локальной отладки.
- **Production Risks:** При аудите следует фокусироваться на рисках облачного контура. Локальные ограничения (VRAM, скорость Ollama и т.д.) рассматриваются как DEV/TEST-only проблемы.

---

# 2. LANGUAGE POLICY

## Язык общения

Gemini CLI ОБЯЗАН общаться с владельцем проекта ТОЛЬКО НА РУССКОМ ЯЗЫКЕ.

На русском должны быть:
- объяснения;
- отчёты;
- TODO;
- комментарии;
- debugging notes;
- summaries;
- архитектурные пояснения.

---

## Язык проекта

Проект является русскоязычным.

Поэтому:
- UI → русский
- UX → русский
- документация → русский
- комментарии → русский (предпочтительно)

НО:
- названия классов
- функций
- переменных
- DTO
- provider
- interfaces

всегда должны быть НА АНГЛИЙСКОМ.

---

# 3. ГЛАВНЫЕ ЦЕЛИ ПРОЕКТА

Реальные цели проекта:

1. AI orchestration
2. Prompt routing
3. Iterative editing
4. Version graph
5. Masking workflows
6. Compare workflows
7. State management
8. Reproducibility
9. Future cloud portability

---

# НЕ ЯВЛЯЕТСЯ ЦЕЛЬЮ

Сейчас НЕ приоритет:
- production scaling
- Kubernetes
- billing
- auth
- monetization
- advanced 3D
- realtime collaboration
- mobile app

---

# 4. АРХИТЕКТУРНЫЕ ПРАВИЛА (ОБЯЗАТЕЛЬНЫ)

# RULE 1 — НИКАКОЙ БИЗНЕС-ЛОГИКИ В UI

Frontend НЕ должен:
- строить prompts;
- принимать AI решения;
- выполнять orchestration;
- содержать generation logic.

Frontend:
- отображает состояние;
- отправляет команды;
- показывает результаты.

---

# RULE 2 — PROVIDER ABSTRACTION ОБЯЗАТЕЛЕН

Gemini НЕ ДОЛЖЕН напрямую привязывать бизнес-логику к:
- Ollama
- Diffusers
- Stable Diffusion
- SQLite
- filesystem
- OpenAI
- Replicate
- конкретным моделям

Всё должно идти через providers/interfaces.

---

# RULE 3 — CLOUD MIGRATION READY

Локальная реализация — ВРЕМЕННАЯ.

Архитектура — ПОСТОЯННАЯ.

Любой local provider должен позже заменяться cloud provider БЕЗ переписывания бизнес-логики.

---

# RULE 4 — НИКАКОЙ СИЛЬНОЙ СВЯЗНОСТИ

Модули общаются только через:
- DTO
- interfaces
- services
- events
- contracts

Запрещено:
- циклические зависимости;
- прямой импорт внутренностей других модулей.

---

# RULE 5 — СТРОГАЯ СТРУКТУРА ПРОЕКТА

Gemini ОБЯЗАН использовать только утверждённую структуру проекта.

Нельзя:
- создавать случайные папки;
- дублировать utilities;
- плодить helper-файлы;
- создавать альтернативные структуры.

---

# RULE 6 — SINGLE RESPONSIBILITY

Каждый модуль делает только одну задачу.

Примеры:
- router → parse prompt
- provider → generation
- versioning → versions
- storage → assets
- queue → task execution

---

# RULE 7 — TRACEABILITY

Все задачи обязаны содержать:
- task_id
- trace_id
- timestamps
- provider metadata
- generation metadata
- seed
- model version

Никакого скрытого состояния.

---

# RULE 8 — LOCAL-FIRST, ASYNC-READY

Сейчас:
- локальная single-user система.

Позже:
- cloud async architecture.

Поэтому:
- всё проектируется async-first.

---

# RULE 9 — НИКАКИХ HARDCODE

Нельзя хардкодить:
- model names
- prompts
- paths
- dimensions
- schedulers
- VRAM limits

Всё должно конфигурироваться.

---

# RULE 10 — GEMINI НЕ МОЖЕТ МЕНЯТЬ АРХИТЕКТУРУ САМ

Gemini может:
- улучшать реализацию;
- улучшать читаемость;
- улучшать стабильность.

Gemini НЕ может:
- менять архитектуру;
- менять provider contracts;
- менять структуру проекта;
- придумывать новый stack.

---

# 5. MVP SCOPE

# ОБЯЗАТЕЛЬНЫЙ MVP

## Backend
- FastAPI
- SQLite
- local filesystem
- task queue abstraction
- REST API
- logging
- version graph

---

## AI
- Ollama router
- local SD provider
- masking system
- prompt parsing
- image editing pipeline

---

## Frontend
- upload
- canvas
- masking tools
- compare slider
- timeline
- prompt input
- progress UI

---

# НЕ ДЕЛАТЬ СЕЙЧАС

Запрещено тратить время на:
- Kubernetes
- Docker swarm
- auth
- billing
- multi-user
- production monitoring
- advanced mesh reconstruction
- gaussian splatting
- mobile app
- realtime collaboration

---

# 6. СТРУКТУРА ПРОЕКТА

```text
roomai/

├── api/
│   ├── routes/
│   ├── dto/
│   ├── middleware/
│   └── dependencies/
│
├── core/
│   ├── router/
│   ├── pipeline/
│   ├── generation/
│   ├── vision/
│   ├── versioning/
│   ├── storage/
│   ├── events/
│   ├── queue/
│   ├── config/
│   ├── logging/
│   └── utils/
│
├── providers/
│   ├── llm/
│   ├── generation/
│   ├── vision/
│   └── storage/
│
├── frontend/
│   ├── js/
│   ├── css/
│   ├── assets/
│   └── index.html
│
├── docs/
├── tests/
├── scripts/
├── data/
├── logs/
├── models/
│
├── config.yaml
├── requirements.txt
├── pyproject.toml
├── README.md
├── GEMINI.md
├── main.py
└── roomai.db
7. CODE STYLE
Python
Python 3.11+
strict typing
async-first
Pydantic DTO
small functions
explicit naming
no hidden side effects
no god classes
Frontend
Vanilla JS или lightweight Vite
modular JS only
no inline scripts
no global mutable state
Naming

Код всегда на английском.

BAD:

создать_задачу()

GOOD:

create_task()
8. PROVIDER CONTRACTS
LLM Provider
class BaseLLMProvider(ABC):

    @abstractmethod
    async def parse_prompt(
        self,
        prompt: str,
        reference_path: str | None = None
    ) -> dict:
        pass
Generation Provider
class BaseGenerationProvider(ABC):

    @abstractmethod
    async def inpaint(self, request):
        pass

    @abstractmethod
    async def img2img(self, request):
        pass

    @abstractmethod
    async def redesign(self, request):
        pass
Vision Provider
class BaseVisionProvider(ABC):

    @abstractmethod
    async def segment(self, image_path, click_points=None):
        pass

    @abstractmethod
    async def estimate_depth(self, image_path):
        pass
Storage Provider
class BaseStorageProvider(ABC):

    @abstractmethod
    async def save_asset(self, file_data, asset_type):
        pass

    @abstractmethod
    async def load_asset(self, asset_id):
        pass
9. TASK FLOW

Каждая задача обязана:

создать trace_id
создать task_id
сохранить metadata
записать logs
сохранить артефакты
создать version
вернуть status
REQUIRED FLOW
request
→ validate
→ create task
→ enqueue
→ execute
→ save artifacts
→ create version
→ emit events
→ return response
10. VERSIONING RULES

Versioning — core feature.

Каждая генерация:

создаёт новую версию;
хранит parent_version_id;
хранит lineage;
хранит diff metadata.

Никогда не перезаписывать assets.

11. STORAGE RULES

Все данные должны храниться только внутри:

./data/

Подпапки:

/projects/
/masks/
/results/
/references/
/cache/
12. LOGGING RULES

Логи должны содержать:

timestamps
trace_id
task_id
provider
execution stage
duration
warnings
fallback events

Путь:

./logs/engine.log
13. EVENT SYSTEM

Обязательные события:

TASK_CREATED
TASK_STARTED
TASK_COMPLETED
TASK_FAILED

MASK_CREATED
MASK_UPDATED

VERSION_CREATED

GENERATION_STARTED
GENERATION_COMPLETED
GENERATION_FAILED
14. DATABASE RULES

SQLite — временное решение.

Архитектура должна быть готова к:

PostgreSQL
cloud storage
async repositories

Никакого raw SQL в routes.

15. FRONTEND PRINCIPLES

Frontend — инструмент тестирования.

Приоритет:

usability
debugging
iteration speed
visibility

НЕ:

animations
marketing UI
pixel perfection
16. PERFORMANCE TARGETS

Текущие цели:

768px generation
<= 6GB VRAM
graceful fallback
recoverable errors

Fallback:

reduce steps
reduce resolution
CPU offload
17. TESTING RULES
  RoomAI Product Intelligence Layer (RPIL) completed.
  SSE Streaming & UI Accordions Stabilization completed.
  Complete cloud deployment blueprints.
  Pre-production stability audit completed.
IN PROGRESS
 None
BLOCKED
None
NEXT PRIORITY
 Review user feedback or execute Beta launch roadmap items (e.g. prompt parse stage exception handling, smart brush).

20. ARCHITECTURAL DECISIONS LOG

2026-06-07:
- Решение: Разработка и интеграция облачных чертежей развертывания (Complete cloud deployment blueprints). Созданы Terraform манифесты (VPC, RDS PostgreSQL, ElastiCache Redis, S3, EKS CPU/GPU node groups), полноценный Helm Chart (values.yaml, API, worker, ingress, pvc, secrets, postgres/redis sub-components), CI/CD конвейер GitHub Actions (lint, test, Docker build & push, EKS upgrade), а также реализована динамическая поддержка S3/R2 в AssetManager и AssetStorageAdapter с автоматическим fallback-режимом. Подробное руководство пользователя задокументировано в docs/CLOUD_DEPLOYMENT.md.
  Причина: Обеспечение готовности RoomAI к горизонтально масштабируемому развертыванию в облачной инфраструктуре AWS/Kubernetes без ручного вмешательства и изменений в коде бизнес-логики.
  План миграции: При переносе в прод Terraform-скрипты создают кластер и базы, Helm-чарт выкатывает сервисы, а GitHub Actions автоматизирует доставку новых релизов на коммиты в main.

- Решение: Исправление багов в SSE-стриминге и стабилизация UI-аккордеонов. Внедрены универсальные методы unsubscribe для PostgreSQLEventBus и InMemoryEventBus, а также переписано ветвление чтения стрима в tasks.py на проверку типа Queue. Исправлена проблема двойного клика для аккордеонов в index.html и добавлены плавные CSS-стили.
  Причина: Устранение падений EventSourceResponse при отключении клиентов или при трансляции событий через PostgreSQLEventBus, что приводило к моментальному скрытию ("миганию") статус-оверлея во фронтенде и блокировало генерацию.
  План миграции: В дальнейшем при переходе на RedisEventBus будет использоваться стандартный метод unsubscribe на уровне pubsub (Redis), который также корректно поддерживается новой логикой.IT.md)
  Generation quality stabilization (SDXL migration, Prompt Composer V2, Style Conflict Resolution, Interior Design Vocabulary)
  Object Replacement Pipeline Fix (strength, localized prompting, mask softening/feathering)
  Remove "Fake AI" (Structured LLM Intent Parser, Degraded Fallback Mode)
  GPU & Pipeline Stability (Global Inference GPU Lock, BaseTaskQueue abstraction)
  Architecture Cleanup (FS decoupling via AssetManager)
  All 29 unit tests pass on Windows
  8 final product readiness and stabilization reports created in `docs/`
  Refactoring: moved blocking ML (TransformationIntelligence) out of FastAPI request thread into PreprocessStage worker
  Engineering review of target1.md bottlenecks completed and documented
  P0 Runtime Invariant Enforcement (Unified Mask Builder, Blending Pipeline, Compositor, Pipeline executor assertions)
  P0 Stabilization & Visual Validation (docs/p0_stabilization_guide.md, run_visual_validation.py, test_failure_injection.py, VRAM OOM fallback verification)
  P1 Visual Intelligence Layer (IC-Light relighting, scene-aware prompt augmenter, advanced visual critic, preview-to-final consistency, adaptive reroll, benchmark suite)
  P2 Interactive Visual Editing Layer Architecture Design (Smart Canvas, Gizmos, RT Preview,
  Object Selection, Scene Graph, Region Inpaint, Partial Replace, Constraints, Live Sync)
  P2 Interactive Relighting & Editing Implementation (Stable Object UUIDs,
  Adaptive Resolution, Stale Previews Cancellation, SSE generation epochs)
  P2.5 Production Hardening & Multi-Session Consistency implemented (scene_state_hash validation, pre-inference stale check, VRAM fragmentation ratio, SSE Ring Buffer limit, Object Lineage chain, Preview-Final Drift delta scoring)
  All 162 unit and integration tests pass on Windows
  Phase P3 & P3.5 Runtime Isolation & Asset Infrastructure completed
  Phase P4: Distributed AI Runtime Platform (PostgreSQL Migration, Distributed Event Bus, Worker runtime, GPU scheduling, S3/R2 migration, Telemetry/Observability, Crash Recovery, Mobile Sync) completed.
  SSE Streaming & UI Accordions Stabilization completed.
  RoomAI Product Intelligence Layer (RPIL) completed.
IN PROGRESS
 None
BLOCKED
None
NEXT PRIORITY
 Review user feedback or execute Beta launch roadmap items.

20. ARCHITECTURAL DECISIONS LOG

2026-06-13:
- Решение: Создан сценарий автоматизации среды разработки Android (`start_android_dev.bat`) в корне проекта. Реализован автоматический поиск путей к Android SDK (adb, emulator), перезагрузка запущенного эмулятора через `adb reboot` или запуск первого доступного AVD с ожиданием `sys.boot_completed=1`. Добавлено копирование файлов `input.jpg` и `backgroundlogin.png` из `foranrstud` в эмулятор (`/sdcard/Download/`) с вызовом медиа-сканера для мгновенного отображения картинок в Галерее. Обеспечен запуск FastAPI бэкенда (на порту 8000 с предварительной очисткой порта) и запуск мобильного Metro Bundler с автодеплоем приложения (`npm run android`).
  Причина: Автоматизация рутинных действий разработчика по запуску локальной экосистемы RoomAI для работы с мобильным приложением и эмулятором.
  План миграции: Локальный запуск `emulator.exe` и `npm run android` при переходе в продакшн заменяются на сборку и дистрибуцию через облачные CI/CD пайплайны (Fastlane, GitHub Actions) с деплоем в Google Play Beta / TestFlight.

2026-06-13 v4:
- Решение: Проектирование и интеграция премиальной векторной системы выделения объектов (Premium SVG Selection System). Разработан модуль `core/vision/contours.py`, реализующий очистку маски (morphological opening/closing, component filtering), извлечение контуров (OpenCV findContours), адаптивное упрощение по Дугласу-Пекеру и сглаживание Безье (cubic bezier tension spline). Добавлен инкрементальный кэш SVG-путей во избежание перерасчета. Внедрена поддержка SVG-путей в эндпоинты сессий и сегментации (`svg_path` в DTO и JSON ответах). Во фронтенде интегрирован интерактивный SVG Overlay Layer поверх холста с поддержкой Outer Glow (размытые SVG фильтры), Inner Fill, Animated Stroke, Hover и Selected интерактивных состояний, а растровая маска на canvas скрывается при наличии вектора.
  Причина: Улучшение визуального качества выделения объектов до уровня Figma, Photoshop Generative Fill и Midjourney Editor, а также оптимизация UI рендеринга.
  План миграции: В будущем при переходе на облачный рендеринг векторные контуры мебели могут сериализоваться в формате SVG/GeoJSON в СУБД PostgreSQL (с поддержкой PostGIS) для построения интерактивных планов помещений и 3D-экспорта.

2026-06-13 v3:
- Решение: Полная локализация инференса и стабилизация vision & product layers. Реализованы REST эндпоинты в `api/routes/vision.py` (`/detect_objects`, `/select_object`, `/segment_image`) с интеграцией YOLOProvider и SAMProvider. Исправлен критический баг в `core/product_intelligence/composition.py`, где вызов `inject_sponsored_items` происходил без `await` (возвращал корутину вместо списка), что ломало эндпоинт `/compose` и тесты RPIL. Исправлена ошибка `NameError` из-за отсутствия `openrouter_provider` в `core/queue/celery_app.py`. Исправлена ошибка `AttributeError` из-за обращения к `.id` вместо `.session_id` у `EditingSession` в `api/routes/sessions.py`.
  Причина: Обеспечение 100% стабильности локального R&D рантайма без использования внешних облачных API, исправление ошибок интеграции бэкенда с фронтендом и прохождение всех 239 тестов.
  План миграции: В продакшене переключение на внешние API (OpenRouter, Replicate, Fal.ai) будет осуществляться изменением флагов в `config.yaml`, а вызовы sponsored-модулей будут переведены в полностью асинхронные бэкграунд-воркеры.

2026-06-13 v2:
- Решение: Доработка и стабилизация мобильного Expo-приложения. Разработан полноценный экран авторизации (`LoginScreen.tsx`) с минималистичным полноэкранным интерфейсом: фоновый рисунок `backgroundlogin.png` растянут во весь экран, сверху расположена надпись с логотипом, а внизу — две моковые кнопки входа («Войти через Google» и «Войти по почте»); обновлен `_layout.tsx` для отображения экрана авторизации неавторизованным пользователям. На главном экране (`HomeScreen`) эмодзи заменены на векторные иконки (`Ionicons`), интегрирована вкладка выбора режимов генерации (либо предзаготовленный стиль, либо промпт, но не оба одновременно) и добавлена кнопка перехода в редактор зон. В `redesign.tsx` разработан полнофункциональный интерактивный Canvas с поддержкой клик-сегментации (SAM), отображением оверлея маски и локального inpaint-редактирования. Исправлены все ошибки сборки TypeScript (прохождение `tsc --noEmit` со статусом 0).
  Причина: Обеспечение визуального и функционального паритета мобильного приложения с веб-версией, удовлетворение требований минимализма, устранение ошибок сборки и интеграция интерактивного холста.
  План миграции: В будущем авторизация переводится на OAuth2 / JWT (Firebase или Auth0), а передача данных холста синхронизируется через асинхронные веб-сокеты и облачное хранилище S3/R2.

2026-06-12 v2:
- Решение: Интеграция HEX/RGB экстракции цветов материалов и стабилизация тестового окружения (Hanging Tests & Loguru Pipe Blocks). Внедрены поля `color_rgb` в `MaterialProfile`, `dominant_colors_rgb` в `SceneGraph` и `SceneAnalysisDTO`. Разработан надежный механизм мокирования ML-методов генерации и SAM клик-сегментации на уровне реестра синглтонов в `tests/validation/test_pipelines.py`. Отключен вывод Console Logger для pytest в `core/logging/logger.py` во избежание зависания пайпов вывода на Windows.
  Причина: Обеспечение 100% стабильности выполнения тестов (все 235 тестов успешно завершаются на Windows за ~4 минуты) и удовлетворение жестких продуктовых требований по извлечению точных цветов (HEX/RGB).
  План миграции: Локальные эвристики квантования палитры будут заменены на облачные API детекции (VLM / Segment Anything Cloud) без изменения интерфейсов DTO.

2026-06-12:
- Решение: Проведение предпроизводственного аудита стабильности RoomAI (PRE-PROD AUDIT). Исправлена критическая ошибка NameError (`variants`) при отправке события `TASK_COMPLETED` в `generation_stage.py`, добавлено сохранение финальных урлов в `task.result`, а также внедрена очистка всех таблиц в фикстуре `db_session` в `tests/conftest.py` для предотвращения утечек данных между тестами, использующими явный commit в aiosqlite. Все 224 теста успешно проходят. Итоговые замеры по памяти, задержкам и сценариям восстановления задокументированы в `docs/pre_prod_audit_report.md`.
  Причина: Обеспечение стабильности и отказоустойчивости локального R&D рантайма при сбоях внешних провайдеров (HTTP 402 OpenRouter) и нехватке памяти GPU (OOM) перед переносом в облако.
  План миграции: Локальная SQLite и транзакционная очистка SQLAlchemy таблиц в conftest заменяются на PostgreSQL RDS (pgvector) с распределенным запуском тестов в GitHub Actions.

2026-06-11:
- Решение: Проектирование и кодовая реализация RoomAI Product Intelligence Layer (RPIL). Добавлены: Catalog Ingestion Pipeline с нормализацией синонимов атрибутов и интеграцией CLIP (Hugging Face с автоматическим Mock/Deterministic fallback для локальной изоляции); Object Matching Engine на базе многокритериальной формулы ранжирования (0.6 CLIP сходство, 0.3 совпадение атрибутов, 0.1 соответствие бюджету); Style & Semantic Layer (вероятностное распределение стилей); Room Composition Engine с оптимизацией бюджета (presets: economy, balanced, premium); Revenue Layer (генерация реферальных ссылок Ozon, Wildberries, Yandex.Market); Learning Layer (накопительный CTR-boost на базе пользовательских кликов и покупок). Все операции интегрированы в базу данных через `ProductRepository` и выставлены наружу через FastAPI эндпоинты в `api/routes/products.py` с покрытием 14 сквозными тестами в `tests/test_rpil.py`.
  Причина: Предоставление связующего визуально-коммерческого слоя между AI-генерацией интерьеров и реальной экономикой маркетплейсов с соблюдением требований локальной автономности, Cloud Ready архитектуры и отказоустойчивости.
  План миграции: В будущем SQLite таблицы `catalog_items` и `user_product_feedback` заменяются на PostgreSQL RDS (поддержка JSONB и расширения pgvector), локальный CLIP выносится в микросервис векторизации, а трекинг кликов переносится с прямой записи на асинхронные очереди сообщений Redis / RabbitMQ.

2026-06-07:
- Решение: Исправление багов в SSE-стриминге и стабилизация UI-аккордеонов. Внедрены универсальные методы unsubscribe для PostgreSQLEventBus и InMemoryEventBus, а также переписано ветвление чтения стрима в tasks.py на проверку типа Queue. Исправлена проблема двойного клика для аккордеонов в index.html и добавлены плавные CSS-стили.
  Причина: Устранение падений EventSourceResponse при отключении клиентов или при трансляции событий через PostgreSQLEventBus, что приводило к моментальному скрытию ("миганию") статус-оверлея во фронтенде и блокировало генерацию.
  План миграции: В дальнейшем при переходе на RedisEventBus будет использоваться стандартный метод unsubscribe на уровне pubsub (Redis), который также корректно поддерживается новой логикой.

2026-05-30:
- Решение: Полная кодовая реализация Phase P4 (Distributed AI Runtime Platform). Внедрены PostgreSQL Migration Layer (SQLAlchemy async engine, PostgreSQL-first с SQLite fallback, JSONB поддержка, optimistic locking на уровне БД, асинхронный migration_manager.py), Distributed Event Bus (EventBusAdapter c InMemoryEventBus, PostgreSQLEventBus и Redis stub), Distributed Worker Runtime (HeartbeatManager, TaskClaimingManager с атомарным лизингом FOR UPDATE SKIP LOCKED), GPU Isolation & Scheduling (GPUScheduler, InferenceReservation с starvation prevention и preview приоритетами), Artifact Cloud Migration (presigned URLs, checksum, multipart в S3/R2), Observability (metrics_registry.py, tracing_runtime.py, structured_logger.py, runtime_telemetry.py), Crash Recovery (чекпоинты, восстановление и orphan очистка) и Mobile Sync контракты (lightweight snapshots, delta sync).
  Причина: Перевод RoomAI в распределенную, отказоустойчивую, готовую к облаку платформу с поддержкой параллельной обработки, приоритизацией GPU и мобильной синхронизацией.
  План миграции: В будущем SQLite и InMemoryEventBus отключаются, в кубернетесе запускаются масштабируемые воркеры на GPU нодах, а для обмена событиями разворачивается Redis.

2026-05-29:
- Решение: Полная кодовая реализация Phase P3.5 (Runtime Isolation & Asset Infrastructure). Внедрены AssetStorageAdapter, LocalFilesystemAssetStorage, RuntimeProvider, WrappedRuntimeProvider, RuntimeProviderRegistry, VRAMOrchestrator, RuntimeJobGraph с логическими чекпоинтами выполнения и BackgroundArtifactSystem (TTL, LRU, DAG branch cleanup).
  Причина: Устранение сильной связности рантайма с локальной файловой системой и конкретными ML-библиотеками, подготовка к распределенному инференсу и облачной миграции.
  План миграции: В будущем LocalFilesystemAssetStorage заменяется на S3/R2-провайдеры, а в-процессный граф работ распределяется через Celery/Redis.

- Решение: Полная кодовая реализация Phase P3 (Persistent Semantic Runtime) в локальном рантайме. Добавлены SceneRuntimeGraph, Material/Lighting profiles, Revision DAG в SessionManager, оптимистичная блокировка, операции MoveObject и RelightRegion, Dirty Region Compiler с crop-only inpaint и кэшированием латентов.
  Причина: Перевод RoomAI в полноценную persistent семантическую среду редактирования с локально оптимизированным частичным рендерингом для экономии ресурсов GPU RTX 3060.
  План миграции: При переносе в облако JSON-описание графа и история дельт будут сохранены в PostgreSQL JSONB с распределенной обработкой задач через Celery.

- Решение: Разработка архитектуры Phase P3 (Semantic Scene Runtime & Persistent Editing System) и создание инженерного пакета.
  Причина: Проектирование persistent графа сцены (SceneRuntimeGraph), операций на основе DAG (non-destructive history), оптимизация инкрементального рендеринга (dirty-region) и обеспечение готовности системы к distributed execution.
  План миграции: Реализация инкрементального композитора, DAG истории сессий и миграция in-memory SSE на распределенный Event Queue.

- Решение: Реализация и стабилизация архитектуры P2.5 Hardening. Добавление оптимистичной блокировки по scene_state_hash, pre-inference проверок устаревания preview_epoch, кольцевого буфера SSE (Ring Buffer) на 200 событий, отслеживания lineage для SceneObject, и дефрагментации VRAM на основе fragmentation_ratio.
  Причина: Устранение гонок при параллельном редактировании интерактивного холста несколькими клиентами, защита GPU от выполнения устаревших задач инференса, предотвращение утечек памяти SSE-клиентов и VRAM OOM при накоплении фрагментации.
  План миграции: В будущем кольцевой буфер SSE заменяется на Redis Pub/Sub, а расчет хэша сцены и lineage переносится в асинхронную шину событий PostgreSQL.


2026-05-28:
- Решение: Кодовая реализация реестра стабильных UUID объектов, адаптивного разрешения,
  отмены превью-задач и SSE-синхронизации эпох P2.
  Причина: Повышение UX интерактивного холста, исключение race conditions при перетаскивании
  Gizmo, оптимизация VRAM за счет fast_mode без выгрузки/нагрузки SDXL.
  План миграции: В будущем реестр UUID переносится в PostgreSQL, SSE заменяется на
  WebSocket соединения через Redis Pub/Sub.

- Решение: Проектирование полной архитектуры интерактивного холста и пообъектного редактирования P2.
  Причина: Преобразование RoomAI в управляемую интерактивную систему редактирования сцены.
  План миграции: Перенос иерархического графа сцены в PostgreSQL, перенос очередей на Celery/Redis.

- Решение: Добавление IC-Light Safety Layer с VRAM-метриками, таймаутами и авто-переключением на CPU fallback при OutOfMemoryError.
  Причина: Предотвращение зависаний пайплайна и крашей инференса на GPU RTX 3060 с 6GB VRAM.
  План миграции: В облачной инфраструктуре таймауты и CPU fallback заменяются на динамический решедулинг Celery/Kubernetes с выделением изолированных инференс-подов.

- Решение: Исправление seed drift (сдвига сидов) на финальном пассе при последовательной генерации шагов.
  Причина: Гарантия 100% визуального детерминизма и предотвращение расхождений (seed desync) между быстрым превью и финальным рендером.
  План миграции: Сохранение сида в облачной базе данных PostgreSQL.

- Решение: Калибровка Visual Critic (вынесение порогов и весов в конфигурацию) и добавление валидации входных данных.
  Причина: Защита цензора от падения при некорректных форматах аргументов и обеспечение гибкости тюнинга критиков.
  План миграции: Перенос конфигурации в сервис-конфигуратор Consul или переменные окружения K8s.

- Решение: Интеграция IC-Light в пайплайн генерации с VRAM-оптимизациями (очистка кэша, запуск релайтинга в кроп-пассах и full-frame пассах).
  Причина: Повышение реализма и когерентности освещения сгенерированных объектов локально на RTX 3060.
  План миграции: В будущем заменить локальный ICLightProvider на cloud-safe вызовы (например, Replicate/FAL API) или запустить на выделенном удаленном GPU-воркере.

- Решение: Реализация Scene-Aware Prompt Augmentation на основе локальных эвристик (сцена, материалы, стили) с бесконфликтным объединением токенов через PromptComposer.
  Причина: Автоматическое обогащение пользовательских запросов деталями окружения для предотвращения over-conditioning и стилистических несоответствий.
  План миграции: Замена локальных модулей анализа сцены на интеллектуальный разбор через облачные VLMs (например, GPT-4o).

- Решение: Создание многофакторного оценщика Visual Critic и Reroll Orchestrator с адаптивной цепочкой решений и выполнением метрик (CLIP, SSIM, L1) на CPU.
  Причина: Автоматическая фильтрация дефектов генерации и интеллектуальная подстройка параметров без риска переполнения VRAM.
  План миграции: Перенос оценки критика на специализированный асинхронный микросервис Visual QA.

- Решение: Механизм Preview-to-Final Consistency (сохранение лучших семян и весов ControlNet во время превью для финального пасса).
  Причина: Устранение дрифта композиции и сохранение сходства между превью и финальным рендером.
  План миграции: Использование cloud-safe S3-хранилища для сохранения латентных состояний и метаданных.

2026-05-27:
- Решение: Внедрение регламента стабилизации (p0_stabilization_guide.md), системы оценки визуальных дефектов (run_visual_validation.py) и тестов с инжекцией сбоев (test_failure_injection.py).
  Причина: Обеспечение надежности рантайма на потребительских GPU при OOM, детерминированная оценка качества сшивания и контроль над обработкой битых масок.
  План миграции: В облаке VRAM-профилирование и OOM-восстановление заменяются на динамический шедулинг подов Kubernetes с GPU нужного размера (T4/A10G) и централизованный сервис оценки качества (Visual QA service).

- Решение: Перевод P0-систем (Hybrid Masking, Contact Shadows, Frequency-Separated Blending) в статус неизбежных рантайм-инвариантов.
  Причина: Замена легаси-путей сшивания и попиксельного слияния на единые точки входа (unified_mask_builder, unified_compositor, unified_blending_pipeline) с жесткой проверкой (enforcement assertions) в PipelineExecutor при завершении таски.
  План миграции: Использование cloud-safe абстракций MaskProcessor для сохранения детерминированности, безопасности при параллельном выполнении и минимизации VRAM в облачном рантайме.

2026-05-25:
- Решение: Перенос TransformationIntelligence.analyze из API-обработчиков (HTTP request thread) в стадию предобработки (PipelineStage.PREPROCESS) фонового воркера.
  Причина: Устранение блокировок event loop FastAPI тяжелым ML-инференсом при создании/редактировании задач.
  План миграции: В облачной инфраструктуре предобработка будет выполняться распределенными воркерами Celery, полностью изолируя API-сервер от ML-вычислений.

2026-05-24:
- Решение: Внедрение BaseTaskQueue (абстракция очереди).
  Причина: Подготовка локальной asyncio.Queue к будущей миграции на Celery + Redis.
  План миграции: В будущем заменить LocalTaskQueue на CeleryTaskQueue.

- Решение: Внедрение глобального GPU Lock (asyncio.Lock).
  Причина: Предотвращение параллельного инференса на GPU и Out Of Memory (OOM) при одновременных запросах.
  План миграции: При переносе в облако заменить на очереди RabbitMQ/Celery с распределенным инференсом на воркерах.

- Решение: Внедрение структурированного LLM Intent Parser.
  Причина: Замена ненадежных регулярных выражений и ключевых слов на умный разбор с fallback в Degraded Mode.
  План миграции: Замена локальной Ollama на OpenRouter/OpenAI API в облаке.

- Решение: Замена абсолютных путей в ML-провайдерах на AssetManager.load_image.
  Причина: Устранение привязки к путям файловой системы Windows/Linux для cloud-safe работы.
  План миграции: Поддержка S3 URIs и бинарных потоков.

Gemini ОБЯЗАН фиксировать:

архитектурные решения;
компромиссы;
временные решения;
planned replacements;
причины изменений.

Формат:

дата
решение
причина
future migration plan
# 21. FUTURE CLOUD MIGRATION (PRE-PRODUCTION CHECKLIST)

ОБЯЗАТЕЛЬНО перед запуском в продакшен (Public Beta / Release):

1.  **Инфраструктура:**
    *   Переключить `database.url` на **PostgreSQL** (убедиться в наличии расширения pgvector для RPIL).
    *   Переключить `storage.provider` на **S3/R2** (настроить бакеты и CORS).
    *   Переключить `queue.provider` на **Celery + Redis** (развернуть воркеры на GPU-нодах).
2.  **Безопасность:**
    *   Заменить `security.admin_token` и все API ключи на переменные окружения.
    *   Настроить SSL/TLS для всех эндпоинтов.
    *   Проверить лимиты `CORS_ALLOW_ORIGINS`.
3.  **Мониторинг:**
    *   Подключить Prometheus/Grafana к эндпоинту `/metrics`.
    *   Настроить Sentry для отслеживания ошибок в рантайме.

---

# 22. ФИНАЛЬНАЯ ИНСТРУКЦИЯ GEMINI

Ты НЕ делаешь:

toy project
demo
quick prototype

Ты создаёшь:
модульную AI orchestration платформу,
которая:

начинается локально;
затем переносится в cloud;
затем масштабируется в mobile product.

Приоритеты:

чистая архитектура;
maintainability;
provider abstraction;
reproducibility;
observability;
portability.

Никогда не жертвуй архитектурой ради скорости.

## Overview
This project, **roomai**, follows a phased development approach:
1. **Foundation:** Professional project skeleton with clean architecture (Current).
2. **Desktop Sandbox:** Validation environment for backend logic (Integrated in `/frontend`).
3. **Backend Implementation:** Refinement of AI pipelines and services.
4. **Mobile Application:** Porting features to a mobile platform.

## Tech Stack
- **Backend:** Python 3.11+ (FastAPI).
- **Database:** SQLite (SQLAlchemy).
- **AI Core:** Diffusers, Transformers, Ollama.
- **Frontend:** HTML/CSS/Vanilla JS (Sandbox).
- **Validation:** Pytest, MyPy, Ruff.

## Development Workflow
- **Research & Strategy:** Always research the codebase and define a strategy before implementation.
- **Surgical Edits:** Use the `replace` tool for targeted changes.
- **Validation:** Run `pytest`, `ruff`, and `mypy` after changes.
- **Documentation:** Maintain `README.md` and `docs/`.

## Project Structure (Mandatory)
- `/api`: REST API implementation.
- `/core`: Core services (Config, DB, Events, Pipeline).
- `/providers`: Abstract interfaces for AI/Storage.
- `/frontend`: Sandbox UI.
- `/data`: Local asset storage (gitignored).

## Conventions
- **Strict Typing:** All Python code must use type hints.
- **Provider Pattern:** Business logic must not depend on specific AI implementations.
- **DTOs:** Use Pydantic for data validation at API and Core boundaries.
- **Line Length:** 100 characters.
