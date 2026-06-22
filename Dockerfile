FROM python:3.10-slim

# Установка переменных окружения
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=off \
    PIP_DISABLE_PIP_VERSION_CHECK=on \
    PIP_DEFAULT_TIMEOUT=100

WORKDIR /app

# Установка системных зависимостей (включая библиотеки для OpenCV, git и curl)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgl1-mesa-glx \
    libglib2.0-0 \
    git \
    curl \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Копируем requirements.txt и устанавливаем зависимости
COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# Копируем остальной исходный код приложения
COPY . .

# Создаем необходимые папки для данных и логов
RUN mkdir -p data/projects data/masks data/results data/references data/cache logs models

# Порт по умолчанию для FastAPI
EXPOSE 8000

# Команда по умолчанию (запуск API)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
