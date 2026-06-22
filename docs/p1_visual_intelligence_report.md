# Отчет об интеграции: P1 VISUAL INTELLIGENCE LAYER

## Введение
Данный отчет описывает проектирование, реализацию и результаты интеграции фазы **P1 Visual
Intelligence Layer** в локальную R&D среду RoomAI v2. Все работы выполнены в соответствии с
требованиями, изложенными в [target1.md](file:///C:/Users/1/Desktop/roomai/target1.md), без нарушения
ранее внедренных рантайм-инвариантов P0.

---

## 1. Full Engineering Design
Архитектура P1 представляет собой надстройку визуального интеллекта над сбалансированным пайплайном
генерации P0:
*   **Scene-Aware Prompt Augmentation:** Обогащает пользовательские запросы информацией о
    материалах, стилях и освещении, предотвращая конфликты стилей благодаря интеграции с
    `PromptComposer` и его механизмами дедупликации/разрешения конфликтов.
*   **IC-Light Relighting:** Позволяет управлять направлением света и осуществлять бесшовное
    переосвещение на этапе кроп-пасса (для заменяемых объектов) и полнокадрового пасса генерации.
*   **Advanced Visual Critic:** Многофакторный цензор, оценивающий геометрические сдвиги,
    когерентность света, SSIM швов, сходство с промптом по CLIP и качество текстур.
*   **Preview-to-Final Consistency:** Механизм фиксации сидов, весов ControlNet и латентов,
    позволяющий финальному кадру выглядеть как улучшенная версия превью.
*   **Adaptive Reroll Orchestration:** Модуль автоматического перезапуска генерации с адаптацией
    параметров (изменение VRAM-разрешения, силы промптов, коэффициентов маски или теней) в случае
    неудовлетворительных оценок цензора.

---

## 2. Runtime Flow Diagram
```mermaid
graph TD
    A[Request] --> B[PipelineExecutor.execute]
    B --> C[Stage: PREPROCESS & Parse Prompt]
    C --> D[Scene-Aware Prompt Augmenter]
    D --> E[Stage: GENERATION - Preview Pass]
    E --> F[Apply Low-VRAM Constraints]
    F --> G[Run SD Inpaint]
    G --> H[Run IC-Light Relight]
    H --> I[Unified Compositor & Blending]
    I --> J[Save Best Seeds & CN Weights]
    J --> K[Advanced Visual Critic Evaluation]
    K -->|Score < 0.75 & Reroll Limit Not Exceeded| L[Adaptive Parameter Adjustment]
    L --> G
    K -->|Score >= 0.75 or Limit Exceeded| M[Stage: GENERATION - Final Pass]
    M --> N[Run SD Inpaint with Best Seed]
    N --> O[Run IC-Light Final Relight]
    O --> P[Unified Compositor & Final Blending]
    P --> Q[Create Version & Save Artifacts]
    Q --> R[Response]
```

---

## 3. File-Level Integration Plan
Новые компоненты и их связи:
1.  **[scene_aware_prompt_augmenter.py](file:///C:/Users/1/Desktop/roomai/core/router/scene_aware_prompt_augmenter.py):**
    Содержит логику обогащения промптов с помощью извлеченных материалов, стилей и освещения.
2.  **[prompt_parse.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py):**
    Интегрирует вызов аугментера на стадии парсинга промпта.
3.  **[ic_light_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/ic_light_provider.py):**
    Абстрагирует запуск модели переосвещения с поддержкой низкоуровневых оптимизаций VRAM.
4.  **[geometry_critic.py](file:///C:/Users/1/Desktop/roomai/core/critic/geometry_critic.py):**
    Анализирует L1-отклонения в сгенерированной геометрии.
5.  **[lighting_critic.py](file:///C:/Users/1/Desktop/roomai/core/critic/lighting_critic.py):**
    Проверяет когерентность теней и освещения на стыках.
6.  **[artifact_critic.py](file:///C:/Users/1/Desktop/roomai/core/critic/artifact_critic.py):**
    Оценивает SSIM шва и четкость текстур с помощью Laplacian variance.
7.  **[reroll_orchestrator.py](file:///C:/Users/1/Desktop/roomai/core/critic/reroll_orchestrator.py):**
    Взвешивает метрики, выставляет общую оценку и определяет ветку адаптации параметров.
8.  **[generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py):**
    Координирует превью/финал прогоны, фиксацию параметров, вызов IC-Light и адаптивные рероллы.

---

## 4. Exact Patch Locations
*   **Prompt Augmentation:** Внедрен в `PromptParseStage.run()` перед вызовом `PromptComposer`.
*   **Relighting:** Интегрирован в `GenerationStage._generate_crop_pass()` и
    `GenerationStage._generate_full_pass()` сразу после сшивания маски, перед финальным композитингом.
*   **Consistency:** Сохранение `best_seeds` и `best_cn_weights` происходит в
    `GenerationStage.run()` во время итераций превью и считывается при запуске финального пасса.
*   **Adaptive Reroll:** Вызывается в цикле внутри `GenerationStage.run()` при наличии флага
    `enable_reroll`.

---

## 5. Data Contracts
Выходной контракт цензора в `reroll_orchestrator.py`:
```python
class CriticDecision:
    final_score: float                # Общий балл (0.0 - 1.0)
    should_reroll: bool               # Флаг необходимости перезапуска
    detected_failures: list[str]      # Список классифицированных ошибок
    suggested_adjustments: dict[str, Any] # Предлагаемые корректировки параметров
```
Пример структуры `suggested_adjustments`:
```json
{
  "strength": 0.65,
  "shadow_factor": 1.2,
  "feathering": 15,
  "guidance_scale": 8.0
}
```

---

## 6. Failure Maps
В таблице ниже приведено соответствие выявляемых сбоев и реакций системы адаптации:

| Тип сбоя | Метод обнаружения | Реакция системы (Adjustment) |
| :--- | :--- | :--- |
| **floating_object** (парящая мебель) | `lighting_critic.py` (низкая плотность тени под объектом) | Увеличение `shadow_factor` на 20%, повторный расчет тени. |
| **lighting_mismatch** (разница света) | `lighting_critic.py` (яркостный контраст краев) | Запуск переосвещения через `ICLightProvider` с нужным направлением. |
| **blurry_textures** (замыливание) | `artifact_critic.py` (Laplacian Variance < порога) | Снижение силы размытия маски, увеличение `guidance_scale`. |
| **geometry_distortion** (искажения) | `geometry_critic.py` (сдвиг ключевых точек L1 > порога) | Увеличение веса `depth_controlnet`, уменьшение `strength` до 0.6. |
| **seam_artifacts** (видимые швы) | `artifact_critic.py` (SSIM на стыке < 0.85) | Увеличение `feathering` для смягчения границ шва, усиление частотного слияния. |

---

## 7. VRAM Impact Tables (RTX 3060 6GB/8GB)
Потребление видеопамяти на различных стадиях пайплайна:

| Операция | Потребление VRAM (Базовое) | Пиковое VRAM (с IC-Light) | Способ оптимизации |
| :--- | :--- | :--- | :--- |
| SDXL Inpainting (512x512) | ~3.8 GB | ~4.2 GB | FP16, Empty Cache после шага |
| SDXL Inpainting (768x768) | ~5.1 GB | ~5.6 GB | Gradient Checkpointing, CPU Offload |
| IC-Light Relighting (512x512)| ~1.5 GB | ~2.1 GB | Ленивая загрузка, выгрузка в CPU |
| CLIP Evaluation | ~0.8 GB | ~0.8 GB (на CPU) | Выполнение цензора строго на CPU |
| **Итого в пике (512x512)** | **~4.5 GB** | **~5.2 GB** | **Безопасно для карт с 6GB VRAM** |

---

## 8. Runtime Latency Estimates
Оценка времени выполнения шагов при работе на RTX 3060:

*   **Scene Analysis & Prompt Augment:** 0.1 сек (процессорные эвристики).
*   **Preview Generation Pass (1 шт.):** 4.5 сек (20 шагов SDXL).
*   **IC-Light Relight Pass (Preview):** 1.8 сек.
*   **Visual Critic Scoring:** 0.5 сек (CLIP + SSIM + Geometry на CPU).
*   **Adaptive Reroll (при 1 повторе):** +6.8 сек.
*   **Final Generation Pass (768x768):** 8.5 сек (30 шагов).
*   **Final Relighting & Compositing:** 2.5 сек.
*   **Общее время пайплайна (без рероллов):** ~17.9 сек.
*   **Общее время пайплайна (с 1 рероллом):** ~24.7 сек.

---

## 9. Benchmark Structure
Спецификация бенчмарков расположена в [metadata.json](file:///C:/Users/1/Desktop/roomai/data/benchmarks/metadata.json).
Структура бенчмарк-сета:
```json
{
  "scenarios": [
    {
      "id": "scenario_01_scandinavian",
      "name": "Scandinavian Light Living Room",
      "style": "scandinavian",
      "prompt": "add a wooden coffee table",
      "image_path": "data/references/living_room.png",
      "mask_path": "data/masks/coffee_table_mask.png",
      "golden_target_score": 0.85
    }
  ]
}
```
Скрипт [run_visual_benchmark.py](file:///C:/Users/1/Desktop/roomai/scripts/run_visual_benchmark.py) автоматически:
1. Загружает сценарии из метаданных.
2. Прогоняет пайплайн RoomAI для каждого кейса.
3. Рассчитывает итоговые баллы через `RerollOrchestrator`.
4. Сравнивает их с `golden_target_score` и сохраняет отчет в `docs/benchmark_report.md`.

---

## 10. Rollback Checkpoints
Для сохранения надежности выполнения в системе предусмотрены точки безопасного отката:
1.  **Откат по VRAM OOM:** Если IC-Light или SDXL вызывают `OutOfMemoryError`, пайплайн перехватывает ошибку, освобождает VRAM с помощью `gc.collect()` и `torch.cuda.empty_cache()`, снижает разрешение до 384px и перезапускает генерацию.
2.  **Откат по сбою IC-Light:** При возникновении любой ошибки в `ICLightProvider.relight()`, система логирует её, возвращает исходное изображение и продолжает композитинг без сбоя пайплайна.
3.  **Откат по критику:** Если три попытки реролла не привели к прохождению порога `0.75`, система возвращает лучший сгенерированный вариант (с максимальным баллом) вместо падения с ошибкой.

---

## 11. Testing Matrix
Новые функции покрыты тестами в [test_p1_visual_intelligence.py](file:///C:/Users/1/Desktop/roomai/tests/test_p1_visual_intelligence.py):

*   `test_scene_aware_prompt_augmentation`: Проверяет интеграцию ключевых слов и предотвращение
    over-conditioning при сборке промпта.
*   `test_ic_light_provider_mock`: Проверяет корректность работы `ICLightProvider` в mock-режиме и
    обработку отсутствующих файлов.
*   `test_advanced_visual_critic_scoring`: Проверяет вычисление многофакторного балла и принятие
    решения о реролле.
*   `test_preview_to_final_consistency`: Интеграционный тест, проверяющий сохранение и передачу
    лучших семян и весов ControlNet между стадиями.

---

## 12. Production-Readiness Checklist
Перед переносом в облачную инфраструктуру необходимо:
- [ ] Заменить локальную `Ollama` в `SceneAwarePromptAugmenter` / `IntentParser` на облачный API
      (OpenAI / OpenRouter).
- [ ] Перенести `ICLightProvider` на выделенный удаленный сервер инференса (Replicate / FAL /
      собственный под в K8s с GPU).
- [ ] Реализовать централизованный кэш для весов моделей CLIP и IC-Light.
- [ ] Настроить Celery-воркеры для выполнения стадий `PREPROCESS` и `GENERATION` вне FastAPI event loop.
- [ ] Заменить SQLite базу данных на распределенную PostgreSQL.
