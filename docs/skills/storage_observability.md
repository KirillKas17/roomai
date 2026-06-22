# Навык: Медиа-пайплайн и Наблюдаемость (storage_observability)

Этот навык описывает стандарты оптимизации хранения изображений (медиа-пайплайна) и обеспечения полной наблюдаемости (observability) бэкенда RoomAI с помощью логов, трассировки и метрик.

---

## 1. Медиа-пайплайн и оптимизация хранения (Storage)

Поскольку обработка изображений высокого разрешения на сервере ресурсоемка, архитектура хранения должна быть максимально легкой и распределенной (готовой к миграции на S3/CDN согласно `GEMINI.md`).

### А) Сжатие изображений и форматы (WebP / AVIF)
* Не храните оригиналы и результаты генерации в тяжелых форматах (PNG, несжатый JPEG).
* Всегда конвертируйте изображения в **WebP** (качество 80-85%) или **AVIF** для отправки клиентам.
* Генерируйте миниатюры (thumbnails) с разрешением 256x256 для быстрого отображения в истории версий проекта на мобильном клиенте.

### Б) Интеграция с Object Storage (S3 / Cloudflare R2)
* Бэкенд никогда не должен раздавать медиафайлы напрямую со своего диска в продакшене.
* Используйте **Presigned URLs** (предварительно подписанные URL) для загрузки файлов клиентом напрямую в S3, минуя бэкенд, и для безопасного скачивания.

Пример генерации Presigned URL для скачивания (Boto3 / AWS S3):
```python
import boto3
from botocore.exceptions import ClientError

def generate_presigned_download_url(bucket_name: str, object_name: str, expiration=3600) -> str:
    s3_client = boto3.client('s3', region_name='eu-central-1')
    try:
        response = s3_client.generate_presigned_url(
            'get_object',
            Params={'Bucket': bucket_name, 'Key': object_name},
            ExpiresIn=expiration
        )
    except ClientError as e:
        logger.error("Ошибка генерации Presigned URL: {error}", error=str(e))
        return ""
    return response
```

---

## 2. Наблюдаемость (Observability)

Поскольку генерация на GPU является асинхронным и многоэтапным процессом, отслеживание состояния задач критично для отладки.

### А) Сквозные идентификаторы (Correlation / Trace IDs)
* Каждый запрос от мобильного приложения должен сопровождаться заголовком `X-Correlation-ID`.
* Этот идентификатор прокидывается через все слои: API -> База данных -> Задача в очереди -> Логи воркера на GPU.
* Это позволяет одной командой в Elastic/Kibana или Grafana Loki отследить весь путь конкретного запроса пользователя.

Пример логера с использованием контекстной переменной:
```python
import structlog
from contextvars import ContextVar

correlation_id_var = ContextVar("correlation_id", default="unknown")

# При логировании контекст автоматически подмешивается в JSON-лог
logger = structlog.get_logger()
logger.info("Starting image generation", task_id="task_123", correlation_id=correlation_id_var.get())
```

### Б) Трейсинг ошибок (Sentry)
* Интегрируйте SDK Sentry во все асинхронные воркеры.
* Ловите фатальные исключения (OOM, сбои CUDA, ошибки скачивания весов) и отправляйте их в Sentry с контекстом задачи (разрешение, промпт, версия модели).

### В) Метрики (Prometheus & Grafana)
На серверах инференса настройте экспорт следующих метрик:
1. **GPU Метрики (через `nvidia-sentry-exporter` или Prometheus GPU Exporter):**
   * `gpu_memory_used_bytes` / `gpu_memory_total_bytes` (утилизация VRAM).
   * `gpu_utilization_ratio` (нагрузка на ядра).
2. **Метрики очереди задач (Queue Metrics):**
   * Количество задач в очереди (Pending).
   * Среднее время ожидания задачи в очереди до начала обработки.
   * Время выполнения инференса (Inference Latency).
3. **Метрики API (FastAPI):**
   * Количество запросов (RPS) по эндпоинтам.
   * Распределение кодов ответов (2xx, 4xx, 5xx).
