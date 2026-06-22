# RoomAI Local Test Engine

## Описание
RoomAI Local Test Engine — это профессиональный локальный движок для тестирования и валидации AI-генерации интерьеров. Проект предназначен для отработки пайплайнов генерации, обработки изображений и управления задачами перед переносом в облачную инфраструктуру.

## Цели локального движка
- Быстрая валидация гипотез по prompt-инжинирингу.
- Тестирование локальных LLM (Ollama) и Diffusion моделей.
- Отработка архитектуры асинхронной обработки задач.
- Создание эталонного набора инструментов для разработки мобильного приложения.

## Архитектура
Проект построен на принципах чистой архитектуры:
- **API Layer:** FastAPI для обработки внешних запросов.
- **Core Layer:** Бизнес-логика, управление задачами и пайплайнами.
- **Providers Layer:** Абстракции для работы с LLM, Generation, Vision и Storage.
- **Frontend Layer:** Легкий JS-песочница для визуализации результатов.

## Структура проекта
```text
/api        - Эндпоинты, DTO, роутинг
/core       - Сердце движка (конфиг, логика, события, БД)
/providers  - Интерфейсы и реализации внешних сервисов
/frontend   - Веб-интерфейс песочницы
/scripts    - Утилиты для разработки
/tests      - Набор тестов
/docs       - Документация архитектуры
/data       - Локальное хранилище ассетов
/logs       - Логи работы системы
```

## Стек технологий
- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLAlchemy.
- **AI Stack:** Torch, Diffusers, Transformers, Ollama (local API).
- **Storage/DB:** SQLite (local), Local FS.
- **Frontend:** Vanilla JS, CSS, HTML.

## Инструкции запуска (Dev)
1. Установите зависимости: `pip install -r requirements.txt`
2. Настройте `.env`: скопируйте из `.env.example`.
3. Запустите backend: `python scripts/start_dev.py`
4. Откройте `frontend/index.html` в браузере.

## Dev Workflow
- Все изменения проходят через Strategy/Plan фазы.
- Обязательная типизация и следование контрактам.
- Написание тестов для новых провайдеров.

## Roadmap
- [x] **Foundation Layer (Phase 1):** Профессиональный каркас, архитектура, контракты.
- [x] **AI Orchestration Foundation (Phase 2):** Жизненный цикл задач, пайплайны.
- [x] **Interactive Editing System (Phase 3):** Маскирование, редактор на Canvas.
- [x] **Real AI Integration (Phase 4):** Интеграция с Diffusers (SD 1.5).
- [x] **Structure-Preserving AI Editing (Phase 5):** Интеграция SAM (авто-маскирование), Depth Anything V2 (геометрия), ControlNet (стабильность).
- [x] **Semantic Interior AI System (Phase 6):** Анализ сцены, определение стиля.
- [x] **Production Readiness Foundation (Phase 7):** Реестр провайдеров.
- [x] **Local Runtime & Validation System (Phase 8):** Скрипт автозапуска, валидатор окружения, AI selftest, дебаг-панель.
- [ ] **Cloud Migration & Realtime (Phase 9):** Подготовка к деплою, Websockets.

## Статус проекта
**Текущая версия:** 0.8.0 (Runtime-Ready)
**Статус:** RoomAI готов к полноценному локальному запуску и тестированию.

### Реализовано:
- **One-Click Startup:** Файл `start_roomai.bat` для автоматической инициализации и запуска.
- **Runtime Validator:** Скрипт проверки зависимостей, CUDA, VRAM и наличия моделей.
- **AI Selftest:** Утилита для автоматической проверки работоспособности всего AI-стека (Inpaint, SAM, Depth).
- **System Health API:** Эндпоинт `/api/v1/system/health` для мониторинга состояния системы.
- **Debug Dashboard:** Интерактивная страница для отслеживания статуса GPU, VRAM и провайдеров.
- **Auto-Initialization:** Автоматическое создание всех необходимых директорий и структур при первом запуске.
- **Documentation:** Полное руководство по локальному запуску (`docs/LOCAL_RUN.md`).


### Не реализовано:
- Реальные интеграции с AI моделями (Ollama, SDXL).
- Логика пайплайна генерации.
- Обработка изображений в Vision провайдерах.
- Сложный UI фронтенда.


## Принципы Provider Abstraction
Любой внешний сервис (генерация, LLM, хранилище) должен быть скрыт за абстрактным интерфейсом в `/providers/`, что позволяет легко менять реализации без изменения core-логики.
