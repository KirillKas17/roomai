# Отчет по prompt-инжинирингу (PROMPT_ENGINEERING_REPORT.md)

## 1. 8-слойная архитектура промптов (Prompt Composer V2)
Вместо хаотичного склеивания строк в RoomAI внедрена строго структурированная система составления промптов [prompt_composer.py](file:///C:/Users/1/Desktop/roomai/core/router/prompt_composer.py). Каждый финальный запрос к нейросети конструируется из 8 независимых слоев:

1.  **Intent Layer** (Слой намерения): Основное действие (например, `"a photo of a completely redesigned living room"` или `"replacing a sofa"`).
2.  **Style Layer** (Слой стиля): Описание целевого стиля интерьера (скандинавский, минимализм, индустриальный и др.).
3.  **Material Layer** (Слой материалов): Конкретные текстуры и премиальные материалы (дерево ореха, травертин, ткань букле).
4.  **Lighting Layer** (Слой освещения): Световая схема пространства (`"warm indirect lighting"`, `"soft afternoon sunlight"`).
5.  **Composition Layer** (Слой композиции): Ракурс камеры и глубина кадра (`"wide-angle shot"`, `"symmetrical architectural view"`).
6.  **Object Constraints Layer** (Слой ограничений): Ограничения на объекты, чтобы избежать нагромождения мебели.
7.  **Preservation Layer** (Слой сохранения структуры): Токены, помогающие сохранить оригинальные стены, окна и планировку.
8.  **Quality Layer** (Слой качества): Эстетические добавки профессиональной съемки (`"architectural digest photography"`, `"high-end interior design catalog"`).

---

## 2. Словарь премиум-дизайна (Premium Interior Vocabulary)
Для устранения дешевых, банальных генераций ("modern sofa", "beautiful room") в генератор внедрена система автоматического обогащения лексикона:

| Базовое слово пользователя | Премиум-замена в промпте |
| :--- | :--- |
| **sofa** | `curved modular sofa in boucle upholstery` |
| **table** | `travertine coffee table` |
| **wood** | `solid walnut wood accents` |
| **walls** | `matte limewash walls` |
| **lighting** | `warm indirect cove lighting` |
| **brass / metal** | `brushed brass fixtures` |
| **photo** | `architectural digest photography, editorial interior shoot` |

Это автоматически поднимает визуальный уровень получаемого интерьера до уровня дорогих журналов о дизайне.

---

## 3. Разрешение конфликтов стилей (Conflict Resolution)
*   **Проблема**: Пользователь в текстовом запросе пишет `"хочу темный индустриальный лофт"`, но при этом в выпадающем меню интерфейса выбран стиль `"Scandinavian"`. Простое объединение строк дает противоречивый промпт `"cozy light scandinavian dark industrial loft loft"`, сбивающий нейросеть с толку.
*   **Решение**:
    *   Реализована система разрешения конфликтов в `PromptComposer`.
    *   Текстовый ввод пользователя признается приоритетным (доминантным).
    *   Если обнаруживается явный конфликт между выбранным из меню стилем и ключевыми словами в тексте запроса, выбранный в меню стиль мягко подавляется или переопределяется, а взаимоисключающие ключевые слова (например, "light pastel colors" и "dark charcoal raw concrete") отфильтровываются.
    *   Это обеспечивает чистоту результирующего промпта и соответствие ожиданиям пользователя.
