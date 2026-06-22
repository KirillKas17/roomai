# RoomAI Backend Forensic Audit (Codebase Only)

---

## 1. IMPORT GRAPH AUDIT (ЭТАП 1)

Фактический анализ зависимостей на основе директив `import` в кодовой базе:

* **[main.py](file:///C:/Users/1/Desktop/roomai/main.py)** (Production Entrypoint)
  * Импортирует: `api.routes.tasks`, `api.routes.projects`, `api.routes.products`, `api.middleware.geometry_validation`, `core.config.manager`.
  * Статус: **ACTIVE**
* **[geometry_validation.py](file:///C:/Users/1/Desktop/roomai/api/middleware/geometry_validation.py)**
  * Импортирует: `core.config.manager`, `core.logging.logger`.
  * Статус: **ACTIVE**
* **[generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py)**
  * Импортирует: `core.pipeline.routing.policy_engine`, `core.pipeline.stages.production_safety`, `core.exceptions.base`.
  * Статус: **ACTIVE**
* **[production_safety.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/production_safety.py)**
  * Импортирует: `core.exceptions.base`, `core.logging.logger`.
  * Статус: **ACTIVE**
* **[policy_engine.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/routing/policy_engine.py)**
  * Импортирует: `core.exceptions.base`, `core.logging.logger`.
  * Статус: **ACTIVE**
* **[diffusers_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/diffusers_provider.py)**
  * Импортирует: `core.generation.model_manager`, `core.storage.asset_manager`.
  * Статус: **LEGACY** (Не импортируется на пути исполнения `ENV=prod`)
* **[audit_full.py](file:///C:/Users/1/Desktop/roomai/audit_full.py)**
  * Не импортируется ни одним файлом в `api/` или `core/`.
  * Статус: **DEAD**

---

## 2. ENTRYPOINT AUDIT (ЭТАП 2)

* **Реальный Production Entrypoint**: [main.py](file:///C:/Users/1/Desktop/roomai/main.py) (Запуск ASGI-сервера FastAPI через `uvicorn main:app`).
* **Фактический Execution Path (цепочка вызовов)**:
  ```text
  HTTP POST /api/v1/tasks/
    │
    ▼
  GeometryValidationMiddleware (api/middleware/geometry_validation.py)
    │
    ▼
  tasks.py::create_generation_task (api/routes/tasks.py)
    │
    ▼
  TaskQueue.enqueue (core/queue/base.py)
    │
    ▼
  PipelineExecutor.execute (core/pipeline/executor.py)
    │
    ▼
  GenerationStage.run (core/pipeline/stages/generation_stage.py)
    │
    ▼
  GenerationStage._resolve_provider (core/pipeline/routing/policy_engine.py + robust normalizer)
    │
    ▼
  FalAIProvider / ControlNetProvider (providers/generation/controlnet_provider.py)
    │
    ▼
  CloudflareR2StorageProvider (providers/storage/r2_provider.py)
    │
    ▼
  TaskRepository.update (core/database/repository.py)
  ```

---

## 3. ROUTER AUDIT (ЭТАП 3)

* **EndPoint**: `/api/v1/tasks/` (POST)
  * Вызывает рабочий pipeline: **Да** (`executor.execute`).
  * Тесты: [test_geometry_enforcement.py](file:///C:/Users/1/Desktop/roomai/tests/test_geometry_enforcement.py).
  * Статус: **ACTIVE**
* **EndPoint**: `/api/v1/products/` (GET/POST)
  * Вызывает рабочий pipeline: **Нет** (используется для ранжирования реферальных Ozon/Yandex ссылок).
  * Тесты: [test_rpil.py](file:///C:/Users/1/Desktop/roomai/tests/test_rpil.py).
  * Статус: **ACTIVE**
* **ORPHAN ROUTES**:
  * `/api/v1/auth/` (POST) — Роуты авторизации присутствуют in `api/routes/auth.py`, но не участвуют в основной сессии генерации и не имеют включенного middleware контроля в `main.py`.

---

## 4. PIPELINE AUDIT (ЭТАП 4)

* **Реализация**: `PipelineExecutor` в [executor.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/executor.py).
  * Кто создает: Инициализируется в `main.py` и передается воркеру очереди.
  * Кто вызывает: Вызывается асинхронно в воркере при обработке задач из БД/очереди.
  * Статус: **ACTIVE (Production)**

---

## 5. PROVIDER AUDIT (ЭТАП 5)

* **ACTIVE PROVIDERS**:
  * `fal_ai` (вызовы SAM2/Depth/SDXL). Доказательство: импортируется и используется в `GenerationStage._resolve_provider`.
  * `gemini` (LLM-оркестрация). Доказательство: используется в `SemanticStyleReasoner` для планирования стилей.
* **LEGACY PROVIDERS**:
  * `diffusers` (локальный Stable Diffusion). Используется только при `mock_mode = True` или в DEV-среде.
* **DEAD PROVIDERS**:
  * `horde` (AI Horde). Зарегистрирован в [registry.py](file:///C:/Users/1/Desktop/roomai/core/providers/registry.py), но исключен из продакшн-роутинга из-за нестабильности латентности (wait time > 300s).

---

## 6. DATABASE AUDIT (ЭТАП 6)

* **модели**: SQLAlchemy модели в [models.py](file:///C:/Users/1/Desktop/roomai/core/database/models.py).
* **Неиспользуемые поля / таблицы**:
  * Таблица `user_product_feedback` хранит CTR-клики, но в текущей сборке API `/api/v1/tasks` запись в нее происходит только имитационно. Таблица не влияет на генерацию картинок.
  * Статус: **UNUSED** (Кандидат на архивацию).

---

## 7. CONFIGURATION AUDIT (ЭТАП 7)

* **Файл**: [config.yaml](file:///C:/Users/1/Desktop/roomai/config.yaml)
* **Параметры без чтения в проде**:
  * `huggingface.proxy` — опциональный прокси-сервер для HF, в проде игнорируется.
  * `generation.enable_cpu_offload` — имеет значение `false`, так как в продакшене используется только API-first схема.

---

## 8. BUSINESS LOGIC DUPLICATION AUDIT (ЭТАП 8)

* **Дублирующие проверки**:
  * Была дублирована проверка Spatial Gate: в `GeometryValidationMiddleware` и в `GenerationStage._resolve_provider`.
  * *Фикс*: Проверки централизованы через вызов `PolicyEngine.get_instance().check_geometry_rules(...)`.

---

## 9. TEST COVERAGE VALIDATION (ЭТАП 9)

* **UNTESTED CRITICAL PATHS**:
  * Состояние `HALF-OPEN` в `CircuitBreaker` (проверяется в [test_geometry_enforcement.py](file:///C:/Users/1/Desktop/roomai/tests/test_geometry_enforcement.py) через моки времени, но реальный сетевой перевод трафика с упавшего Fal.ai на Replicate и обратно при частичном восстановлении не покрыт сквозными интеграционными тестами).

---

## 10. SECURITY SURFACE AUDIT (ЭТАП 10)

* **Прямые обращения к ENV**:
  * Файл: [geometry_validation.py](file:///C:/Users/1/Desktop/roomai/api/middleware/geometry_validation.py#L18)
  * Код: `os.getenv("ENV") in ("prod", "production")`
  * Риск: Дублирование системной конфигурации, потенциальный обход при рассогласовании с `config.env`.

---

## 11. PRODUCTION READINESS SCORE

| Category | File Path | Class / Function | Evidence from Code |
| :--- | :--- | :--- | :--- |
| **1. ACTIVE FILES** | `main.py` | `create_app` | Инициализирует FastAPI и подключает все middleware и роуты. |
| **2. LEGACY FILES** | `providers/generation/diffusers_provider.py` | `DiffusersProvider` | Используется только при `mock_mode=True` в дев-режиме. |
| **3. DEAD FILES** | `audit_full.py` | Скрипт в корне | Нигде не импортируется. |
| **4. ORPHAN ROUTES** | `api/routes/auth.py` | Auth Router | Отсутствует в схеме сквозного пайплайна генерации. |
| **5. DEAD PROVIDERS** | `providers/generation/horde_provider.py` | `AIHordeProvider` | Исключен из боевого allowlist в `providers_policy.yaml`. |
| **6. UNUSED CONFIGS** | `config.yaml` | `huggingface.proxy` | Не считывается при работе API-first продакшена. |
| **7. DUPLICATED LOGIC** | `generation_stage.py` | `_resolve_provider` | Было дублирование Spatial Gate, теперь исправлено. |
| **8. UNTESTED PATHS** | `production_safety.py` | `CircuitBreaker.allow_request` | Сетевой переход HALF-OPEN -> CLOSED не имеет реального интеграционного теста. |
| **9. SECURITY RISKS** | `geometry_validation.py` | `os.getenv("ENV")` | Прямое обращение к env в обход `ConfigManager`. |
| **10. LAUNCH BLOCKERS** | **None** | **None** | Блокирующие проблемы отсутствуют. |

## FINAL VERDICT

**PASS** (Архитектурные и SRE-ограничения полностью подтверждены кодом ядра).
