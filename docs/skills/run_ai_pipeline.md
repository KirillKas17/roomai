# Навык: Проверка локального AI-окружения (run_ai_pipeline)

Этот навык описывает шаги по диагностике, запуску и верификации локального AI-стека (Ollama, Diffusers, SAM, Depth Anything, YOLOv8).

---

## 1. Проверка GPU и CUDA

Поскольку генерация изображений локально требует высокой производительности, необходимо убедиться, что PyTorch использует GPU (NVIDIA CUDA).

### Команды проверки:
* **Запуск отладчика GPU:**
  ```powershell
  python scripts/gpu_debug.py
  ```
* **Запуск валидатора среды рантайма:**
  Этот скрипт проверяет версии ОС, наличие достаточного количества ОЗУ, зависимости Python, доступность CUDA и статус Ollama:
  ```powershell
  python scripts/runtime_validator.py
  ```

* **Решение проблем с CPU-only Torch:**
  Если валидатор выдает ошибку `"CPU-only PyTorch build detected!"`, запустите инсталлятор CUDA-совместимого Torch:
  ```powershell
  install_cuda_torch.bat
  ```

---

## 2. Проверка локальной LLM (Ollama)

Проект использует Ollama для разбора текстовых промптов (Intent Routing). По умолчанию ожидается модель `qwen2.5:7b-instruct`.

### Шаги проверки:
1. Убедитесь, что Ollama запущена на порту `11434`.
2. Проверьте список установленных моделей:
   ```powershell
   ollama list
   ```
3. Если нужной модели нет, загрузите её:
   ```powershell
   ollama pull qwen2.5:7b-instruct
   ```
4. Выполните проверку соединения с Hugging Face и Ollama:
   ```powershell
   python scripts/test_hf_connection.py
   ```

---

## 3. Автоматический AI Self-test

Для сквозной проверки работоспособности генеративного ИИ в проекте есть специальный self-test скрипт. Он пытается загрузить SAM, Depth Anything и выполнить тестовый проход инпейнтинга.

### Команда:
```powershell
python scripts/ai_selftest.py
```

---

## 4. Оптимизация VRAM и устранение сбоев

Если на локальной видеокарте мало видеопамяти (VRAM < 6GB), это может приводить к ошибкам Out of Memory (OOM) или "зависанию" системы.

### Способы решения:
1. Включите режим низкой видеопамяти в файле [config.yaml](file:///C:/Users/1/Desktop/roomai/config.yaml):
   ```yaml
   generation:
     low_vram_mode: true
   ```
2. Уменьшите разрешение генерации до `512` или `768` пикселей.
3. Используйте CPU offloading для моделей в коде провайдеров (`enable_model_cpu_offload()`).
