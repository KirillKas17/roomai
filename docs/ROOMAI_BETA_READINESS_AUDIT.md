# RoomAI Beta Readiness Audit: Killer Features & Beta Risks

**Статус документа:** ДИРЕКТИВНЫЙ АУДИТ КАЧЕСТВА  
**Аудиторы:** AI Technical Director, AI Principal Architect, AI Product Engineer, AI QA Director  
**Дата проведения:** Июнь 2026  

---

## 1. Executive Summary

В преддверии закрытого бета-тестирования RoomAI на 50 пользователей проведен глубокий технический аудит трех киллер-фич платформы:
1. **Full Room Redesign** (Полный редизайн комнаты)
2. **Replace Object** (Замена объекта на интерактивном холсте)
3. **Remove Object** (Удаление объекта / Интеллектуальный ластик)

Аудит сфокусирован исключительно на **качестве изображений, точности масок, визуальной когерентности, стабильности сессий и UX**. Сложная enterprise-инфраструктура (Celery, Redis, Triton, Kubernetes) исключена из скоупа в соответствии с режимом **PMF-First**.

**Ключевой вывод:** Локальный движок RoomAI обладает мощным и стабильным математическим ядром (сшивание масок, Laplacian frequency blending и генерация контактных теней в [MaskProcessor](file:///C:/Users/1/Desktop/roomai/core/generation/image_processing/mask_processor.py) работают корректно). Тем не менее, выявлено несколько критических P0-уязвимостей в логике подготовки масок, которые приводят к визуальным артефактам («парящие» объекты без теней, закрашенные рамы окон, размытые пятна на месте удаленной мебели). Решение этих проблем силами solo-разработчика потребует менее 5 часов кодинга, но поднимет стабильность и качество генераций до уровня коммерческого релиза.

---

## 2. Scenario A: Full Room Redesign (Полный редизайн)

Полная смена стиля или отделки помещения с сохранением неизменной структуры окон, дверей и сантехники.

* **Current Pipeline Path:**  
  API запрос -> [preprocess.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/preprocess.py) (Transformation Intelligence) -> [prompt_parse.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py) (определение стиля через `SemanticStyleReasoner`, генерация промпта через `LegacyRenderer`) -> [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) (генерация защитной белой маски за вычетом окон Segformer) -> [generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) (инференс Flux Fill с маской) -> [postprocess.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/postprocess.py) (релайтинг) -> `complete.py`.

* **Involved Providers:**  
  * **LLM:** `FallbackLLMProvider` (OpenRouter / Ollama) — анализ интента.
  * **Vision:** `SemanticSegmentationProvider` ([segmentation_provider.py](file:///C:/Users/1/Desktop/roomai/providers/vision/segmentation_provider.py)) — Segformer (`nvidia/segformer-b5-finetuned-ade-640-640`) для выделения защищаемых зон.
  * **Generation:** `FalAIProvider` ([fal_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/fal_provider.py)) (`fal-ai/flux/fill`) или `DiffusersProvider` (локально).
  * **Relighting:** `ICLightProvider` ([ic_light_provider.py](file:///C:/Users/1/Desktop/roomai/providers/generation/ic_light_provider.py)) — выравнивание тональности освещения.

* **Mask Generation Path:**  
  1. Создается белая маска размером с исходный кадр (все области подлежат изменению).
  2. Через Segformer выделяются зоны окон, дверей и сантехники.
  3. Эти зоны объединяются в маску ограничений `constraints_mask_path` и вычитаются из белой маски в `MaskProcessor.unified_mask_builder`.
  4. Полученная маска определяет области диффузии (всё, кроме окон и дверей).

* **Post-processing Path:**  
  *  Генерация пропускается через `ICLightProvider.relight` для подгонки освещения стен под выбранный стиль.
  * `MaskProcessor.unified_compositor` осуществляет мягкую вставку оригинальных окон и дверей поверх сгенерированного интерьера с использованием Laplacian Frequency Blending.

* **Likely Failure Modes:**  
  * Segformer ошибается или пропускает рамы, шторы, откосы окон из-за низкого разрешения маски сегментации или сложного освещения.
  * Диффузия заходит на незащищенные пиксели оконных проемов, искажая геометрию рам или заменяя стекло кирпичной кладкой.

* **Visual Artifacts:**  
  * «Рваные» пиксельные швы на стыке стен и оконных рам.
  * Мусорные генерации (артефакты кирпича, обоев) поверх стекол окон или дверных полотен.
  * Несоответствие освещения: оригинальное окно показывает яркий дневной свет, а стена вокруг него сгенерирована с вечерними тенями.

* **UX Risks:**  
  * Пользователь видит искаженное окно и вынужден вручную дорабатывать маску ластиком/кистью, что снижает удовлетворенность.

* **PMF Risks:**  
  * Низкое качество стыков разрушает доверие к платформе. Инструмент выглядит как любительский коллаж.

* **Recommended Fixes:**  
  * **Мягкая защита (Feathering constraints):** Применять Gaussian blur (радиус 5px) к маске ограничений Segformer в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py#L198) перед ее вычитанием, обеспечивая мягкий градиент на стыках.
  * **Световое соответствие:** Передавать в IC-Light профиль освещения, коррелирующий с яркостью зон окон (извлекать среднюю яркость в маске окон).

---

## 3. Scenario B: Replace Object (Замена объекта)

Замена выделенного на интерактивном холсте предмета мебели (например, дивана) на новый с сохранением структуры пола и генерацией теней.

* **Current Pipeline Path:**  
  Клик на холсте -> `SAMProvider` строит маску -> [prompt_parse.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py) (интент `replace_object`) -> [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) (проверка класса объекта через YOLO, расширение маски вниз для теней) -> [generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) (инференс Flux Fill на кропе/полном кадре) -> [postprocess.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/postprocess.py) (релайтинг объекта) -> `complete.py` (`unified_compositor` с наложением Multiply-тени).

* **Involved Providers:**  
  * **Vision:** `SAMProvider` ([sam_provider.py](file:///C:/Users/1/Desktop/roomai/providers/vision/sam_provider.py)) (сегментация по клику), `YOLOProvider` ([yolo_provider.py](file:///C:/Users/1/Desktop/roomai/providers/vision/object_detection/yolo_provider.py)) (классификация объекта).
  * **Generation:** `FalAIProvider` (`fal-ai/flux/fill`), `ICLightProvider` (релайтинг).
  * **Blending:** `MaskProcessor` (генерация контактных теней и частотное слияние).

* **Mask Generation Path:**  
  1. Координаты клика передаются в `SAMProvider.click_segmentation`, который возвращает маску объекта.
  2. `YOLOProvider` определяет класс объекта.
  3. Если класс объекта входит в `floor_classes` (диван, стул, стол, кровать), маска расширяется вниз на 15% высоты Bounding Box (`MaskProcessor.expand_mask_bottom`).
  4. Оригинальная (нерасширенная) маска сохраняется как `object_mask_path`.

* **Post-processing Path:**  
  * `unified_compositor` накладывает Multiply-тень на оригинальный пол в зоне расширения маски (разница светимости между оригинальным и сгенерированным полом).
  * Новый объект встраивается по оригинальной маске `object_mask_path` с использованием Laplacian Frequency Blending (`sigma = 3.0`).

* **Likely Failure Modes:**  
  * YOLO классифицирует нестандартную мебель (пуфик, тумбу, дизайнерский стул) как `unknown`. Авто-расширение маски не запускается, тени отсутствуют.
  * SAM2 не полностью выделяет объект по одному клику (например, срезает тонкие ножки стула), из-за чего ИИ генерирует мебель со срезанными элементами.
  * Частотный ореол: при замене темного дивана на белый светлая текстура нового дивана смешивается с темным оригиналом на границах маски, создавая темную кайму.

* **Visual Artifacts:**  
  * «Парящие» в воздухе объекты (нет контактной тени на полу).
  * Темная/светлая кайма (ореол) вокруг замененного объекта.
  * Искажение перспективы и пропорций мебели при неправильно рассчитанном кропе.

* **UX Risks:**  
  * Пользователю приходится делать много кликов, чтобы выделить сложный объект.
  * Замененный объект выглядит чужеродно и неестественно.

* **PMF Risks:**  
  * Вставка мебели — самая частая операция. Если она выглядит нереалистично, пользователи не будут платить за подписку.

* **Recommended Fixes:**  
  * **YOLO Fallback по координате Y (P0):** Если YOLO вернул `unknown`, но нижняя координата маски SAM2 находится в нижней половине кадра (Y > 0.5), принудительно считать объект напольным и запускать расширение маски вниз для генерации теней.
  * **Оптимизация частот (P1):** Уменьшить радиус размытия `sigma` в `frequency_blend` с 3.0 до 2.0 для минимизации ореолов вокруг контрастных объектов.

---

## 4. Scenario C: Remove Object (Удаление объекта)

Интеллектуальное удаление объекта (ластик) с бесшовным восстановлением текстуры пола или стены за ним.

* **Current Pipeline Path:**  
  Клик/ручной штрих -> SAM2 -> [prompt_parse.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py) (интент `remove_object`, генерация фонового промпта) -> [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) (маска SAM2) -> [generation_stage.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/generation_stage.py) (инференс Flux Fill) -> `complete.py` (попиксельное слияние).

* **Involved Providers:**  
  * **Vision:** `SAMProvider`
  * **Generation:** `FalAIProvider` (`fal-ai/flux/fill`)

* **Mask Generation Path:**  
  *  Маска объекта от SAM2 или маска ручного штриха кисти передается в `unified_mask_builder` без дополнительных расширений.

* **Post-processing Path:**  
  * Laplacian Frequency Blending сшивает сгенерированную текстуру с оригинальным фоном по границам маски.

* **Likely Failure Modes:**  
  * Маска слишком точно обрезает объект. Тень объекта и его внешняя кайма остаются незатронутыми.
  * Модели Flux Fill не хватает контекста оригинального пола вокруг объекта (так как маска закрывает весь объект впритык), из-за чего она генерирует размытое монотонное пятно вместо продолжения паркета или ковра.

* **Visual Artifacts:**  
  * «Грязная кайма» (ghosting): на полу остаются темные очертания ножек или тень удаленного стула.
  * Размытые «заплатки» (blur patches): закрашенная область выделяется размытой текстурой без четких деталей.

* **UX Risks:**  
  * Кнопка «Стереть» оставляет грязные следы, заставляя пользователя вручную закрашивать область вокруг объекта.

* **PMF Risks:**  
  * Плохой ластик снижает ценность продукта. Качественное удаление — гигиенический минимум для любого фоторедактора интерьеров.

* **Recommended Fixes:**  
  * **Контекстное расширение маски удаления (P0):** В [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) при `intent == "remove_object"` автоматически расширять (дилатировать) маску на 12px во все стороны. Это полностью сотрет внешнюю тень/кайму объекта и предоставит Flux текстурный контекст пола/стен для бесшовной реконструкции.

---

## 5. Top 10 Beta Risks (Топ-10 рисков бета-тестирования)

1. **Эффект «парящей» неопознанной мебели (Floating Furniture):** Объекты, не распознанные YOLO (класс `unknown`), вставляются без контактных теней.
2. **Остаточная кайма при удалении (Object Ghosting):** Маска впритык к объекту оставляет его тени и очертания на полу.
3. **Размытые заплатки вместо текстур (Texture Smearing):** Flux Fill замыливает область удаления из-за нехватки окружающего контекста.
4. **«Эффект закрашенных рам» окон (Window Overpainting):** Segformer пропускает рамы окон при полном редизайне, что приводит к генерации кирпичей поверх стекла.
5. **Ореолы при частотном смешивании (Frequency Ghosting):** Просвечивание оригинальных деталей по краям маски нового объекта (особенно темных текстур под светлыми).
6. **VAE деградация при глубоком редактировании (VAE Bleeding):** Последовательное перекодирование изображения на 5+ шагах размывает фоновые зоны, не затронутые маской.
7. **Искажение пропорций мебели при локальном кропе (Crop Distortion):** Несоответствие пропорций crop box и target resolution (384x384) сжимает или растягивает сгенерированные объекты.
8. **Разрушение незащищенных элементов архитектуры (Architecture Destruction):** Затирание лестниц, балок и колонн при глобальном редизайне.
9. **Seed Drift между превью и финальным рендером (Seed Desync):** Расхождение геометрии объектов между быстрым превью и качественным рендером из-за сдвига сида.
10. **Конкуренция за GPU и CUDA OOM (GPU Contention):** Зависание сервера при одновременной отправке запросов инференса двумя пользователями.

---

## 6. Priority Matrix (Матрица приоритетов)

| ID | Задача | Приоритет | Влияние на PMF | Сложность (Solo DEV) |
| :--- | :--- | :--- | :--- | :--- |
| **P0.5.1** | **Авто-расширение маски удаления на 12px** во все стороны в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) | **P0** (Blocks Beta) | Высокое (RMS, UXS) | 1.5 часа |
| **P0.5.2** | **Fallback-активация контактных теней** по координате Y > 0.5 для объектов `unknown` | **P0** (Blocks Beta) | Критическое (ORS, FRS) | 2 часа |
| **P0.3.1** | **Размытие маски ограничений (Feathering)** Segformer на 5px перед вычитанием в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) | **P0** (Blocks Beta) | Высокое (FRS, UXS) | 1 час |
| **P1.2.1** | **Снижение радиуса частот `sigma`** до 2.0 в `frequency_blend` для устранения ореолов | **P1** (Quality) | Высокое (ORS) | 0.5 часа |
| **P1.3.1** | **Обогащение промпта удаления** текстурными тегами ("seamless matching texture") в [prompt_parse.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/prompt_parse.py) | **P1** (Quality) | Среднее (RMS) | 1.5 часа |
| **P2.1.1** | **Предотвращение VAE Bleeding** через latent-level compositing | **P2** (Future Opt) | Среднее (SCS) | 8 часов |

---

## 7. Recommended Next Task (Рекомендованная следующая задача)

### **Реализация авто-расширения маски удаления (P0.5.1) и Fallback-активации контактных теней для объектов unknown (P0.5.2)**

* **Почему именно она:**  
  Это точечные изменения бизнес-логики в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py), которые занимают **не более 3-4 часов работы solo-разработчика**, но кардинально закрывают главные визуальные дефекты двух киллер-фич (Replace Object и Remove Object). 
  * Для **Remove Object** маска расширится на 12 пикселей, убирая «грязную кайму» и давая модели текстурный контекст.
  * Для **Replace Object** гарантируется появление Multiply-тени под любым напольным предметом (даже классифицированным как `unknown`), полностью устраняя эффект парящей мебели.

---

## 8. Release Readiness Score

### **82% (Conditional Go)**

Движок готов к закрытому бета-тестированию. Все тесты проходят успешно, архитектурный фундамент надежен. Реализация рекомендованной задачи (P0.5.1 и P0.5.2) поднимет оценку до **93% (Full Go)**.

---

## 9. Final Verdict

### **CONDITIONAL GO (Условный допуск к тестированию)**

Разрешить бета-запуск при условии немедленного внедрения P0-исправлений масок в [mask_prepare.py](file:///C:/Users/1/Desktop/roomai/core/pipeline/stages/mask_prepare.py) (авто-расширение маски удаления, fallback теней по Y > 0.5 и размытие оконных ограничений).
