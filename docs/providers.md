# Система Провайдеров

## Принципы
Все внешние зависимости реализуются через интерфейсы (Abstract Base Classes) в `providers/base.py`.

## Типы провайдеров
- **LLM Provider:** Интерфейс для текстовых моделей (Ollama, GPT).
- **Generation Provider:** Интерфейс для генерации изображений (Stable Diffusion, Midjourney API).
- **Vision Provider:** Анализ изображений и удаление фона (ONNX, Rembg).
- **Storage Provider:** Хранение ассетов (Local FS, S3).

## Регистрация
Провайдеры инициализируются при запуске приложения на основе `config.yaml` и внедряются через Dependency Injection.
