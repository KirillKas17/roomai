# Руководство по облачному развертыванию (Cloud Deployment Guide)

Этот документ содержит архитектурный план и практическое руководство по развертыванию платформы **RoomAI** в облачной инфраструктуре AWS с использованием Kubernetes (EKS), PostgreSQL (RDS), Redis (ElastiCache) и S3/R2-совместимого хранилища.

---

## 1. Обзор архитектуры продакшн-окружения

Для обеспечения высокой отказоустойчивости, безопасности и экономии на GPU-инференсе архитектура RoomAI разделена на несколько изолированных слоев:

```mermaid
graph TD
    User([Пользователь]) --> Ingress[Ingress Controller - Nginx]
    Ingress --> API[FastAPI API Pods - CPU Nodepool]
    API --> DB[(RDS PostgreSQL)]
    API --> Cache[(ElastiCache Redis)]
    API --> S3[(AWS S3 / Cloudflare R2)]
    
    Cache --> Workers[Celery Workers - GPU Nodepool]
    Workers --> DB
    Workers --> S3
    Workers --> FAL[FAL.ai / Replicate Cloud APIs]
```

### Основные компоненты:
1. **API Gateway & Web-сервер (FastAPI):** Размещается на бюджетных CPU-нодах в приватных подсетях. Масштабируется горизонтально с помощью HPA (Horizontal Pod Autoscaler).
2. **Асинхронные воркеры (Celery):** Запускаются на GPU-нодах (например, инстансы `g4dn.xlarge` с NVIDIA T4) для локального инференса или на обычных CPU-нодах при переключении на облачное API (`FAL_API_KEY`). Изолированы через Taints/Tolerations.
3. **База данных (PostgreSQL):** Управляемый кластер RDS PostgreSQL с настроенным пулом соединений и автоматическим резервным копированием.
4. **Очередь задач и кэш (Redis):** Управляемый ElastiCache Redis для координации задач Celery и кэширования сессий.
5. **Хранилище ассетов (S3 / R2):** Объектное хранилище для проектов, оригинальных изображений и масок с прямым доступом через Presigned URLs для снижения сетевой нагрузки на API-сервер.

---

## 2. Развертывание инфраструктуры через Terraform

Все инфраструктурные ресурсы AWS описаны в папке [deploy/terraform/](file:///C:/Users/1/Desktop/roomai/deploy/terraform).

### Что создается:
* **VPC & Сеть:** VPC с 2 публичными подсетями (для балансировщиков), 2 приватными подсетями (для EKS-нод) и 2 изолированными подсетями баз данных. NAT Gateway обеспечивает безопасный доступ нод во внешнюю сеть.
* **База данных:** RDS PostgreSQL (`db.t4g.micro` по умолчанию с масштабированием до 100 ГБ).
* **Redis:** Кластер ElastiCache Redis.
* **EKS (Kubernetes):** Кластер EKS с двумя группами узлов:
  * **CPU Node Group:** 2-5 узлов (`t3.medium`) для запуска API и системных подов.
  * **GPU Node Group:** 0-4 узлов (`g4dn.xlarge`) для тяжелого инференса (автоматически масштабируется до 0 при отсутствии нагрузки для экономии бюджета).
* **S3 Bucket:** Корзина для хранения ассетов с правилами жизненного цикла (автоочистка временного кэша и масок через 7 дней).
* **IRSA (IAM Roles for Service Accounts):** Механизм привязки роли AWS IAM к Kubernetes ServiceAccount для безопасного доступа подов к S3 без жестко прописанных ключей доступа (`AWS_ACCESS_KEY_ID`).

### Инструкция по запуску:

1. Перейдите в папку с конфигурацией:
   ```bash
   cd deploy/terraform
   ```
2. Инициализируйте провайдеров Terraform:
   ```bash
   terraform init
   ```
3. Проверьте план создаваемых ресурсов:
   ```bash
   terraform plan -out=tfplan.binary
   ```
4. Примените конфигурацию для развертывания ресурсов в AWS:
   ```bash
   terraform apply tfplan.binary
   ```
5. После успешного завершения Terraform выведет EKS Cluster Name, S3 Bucket Name и адреса баз данных. Настройте локальный `kubectl`:
   ```bash
   aws eks update-kubeconfig --region us-east-1 --name roomai-production-eks
   ```

---

## 3. Развертывание приложения через Helm

Helm-чарт в папке [deploy/helm/roomai/](file:///C:/Users/1/Desktop/roomai/deploy/helm/roomai) упаковывает приложение для Kubernetes.

### Шаги развертывания:

1. Настройте файл значений [values.yaml](file:///C:/Users/1/Desktop/roomai/deploy/helm/roomai/values.yaml). Укажите адреса внешних баз данных, полученные из Terraform:
   ```yaml
   database:
     useExternal: true
     url: "postgresql+asyncpg://roomai_prod:SECURE_PASSWORD@DATABASE_ENDPOINT:5432/roomai_prod_db"
   
   redis:
     useExternal: true
     host: "REDIS_ENDPOINT"
   
   storage:
     provider: "s3"
     s3:
       bucketName: "roomai-production-assets-bucket"
       regionName: "us-east-1"
   ```

2. Создайте секрет Kubernetes с API ключами:
   ```bash
   kubectl create namespace roomai
   kubectl create secret generic roomai-secrets \
     --namespace roomai \
     --from-literal=DATABASE_URL="postgresql+asyncpg://roomai_prod:PASSWORD@DATABASE_ENDPOINT:5432/roomai_prod_db" \
     --from-literal=FAL_API_KEY="your-fal-api-key" \
     --from-literal=OPENROUTER_API_KEY="your-openrouter-key" \
     --from-literal=HF_TOKEN="your-huggingface-token"
   ```

3. Установите чарт Helm:
   ```bash
   helm upgrade --install roomai-prod ./deploy/helm/roomai --namespace roomai
   ```

---

## 4. CI/CD пайплайн (GitHub Actions)

В файле [.github/workflows/deploy.yml](file:///C:/Users/1/Desktop/roomai/.github/workflows/deploy.yml) настроен автоматический конвейер сборки и развертывания:

1. **Тестирование:** При каждом коммите и PR запускаются линтинг кода (`ruff check`) и юнит-тесты (`pytest`) в изолированном mock-режиме.
2. **Сборка образа:** При слиянии изменений в ветку `main` пайплайн собирает оптимизированный Docker-образ приложения.
3. **ECR Registry:** Образ тегируется хэшем коммита и тегом `latest`, после чего отправляется в приватный репозиторий Amazon ECR.
4. **Helm Upgrade:** Пайплайн авторизуется в кластере EKS и обновляет релиз Helm, безопасно передавая новые теги образов и секреты окружения.

---

## 5. Специфические настройки GPU & VRAM в облаке

При развертывании воркеров на физических видеокартах в облаке активируются следующие оптимизации:

* **Tolerations & Node Selector:** Воркеры автоматически запускаются на узлах с меткой `accelerator: nvidia-gpu` и обходят ограничение `sku=gpu:NoSchedule`. Это гарантирует, что обычные веб-сервисы FastAPI не будут тратить дорогую видеопамять.
* **Стабилизация VRAM (VRAM Fragmentation Threshold):** Воркеры следят за фрагментацией видеопамяти и при достижении порога `0.15` автоматически инициируют дефрагментацию и сборку мусора для предотвращения ошибок Out of Memory (OOM).
* **Приоритизация превью (Preview Priority):** При высокой очереди генерации воркер резервирует GPU под быстрые превью-задачи (preview_epoch), сдвигая финальные рендеры в очередь, что дает пользователю мгновенный визуальный отклик в интерфейсе.

---

## 6. Безопасность и хранение данных в продакшене

* **S3 Presigned URLs:** Загрузка файлов пользователей на холст и скачивание результатов происходят по временным ссылкам с ограниченным сроком действия (3600 секунд), исключая публичный доступ к корзине S3.
* **Database migrations on boot:** При старте подов API контейнер автоматически запускает асинхронный менеджер миграций PostgreSQL (`migration_manager.py`), гарантируя актуальность схемы данных БД без ручного вмешательства.
* **Shared Storage Decoupling:** Использование S3-адаптера полностью устраняет необходимость в общих дисках `ReadWriteMany` (RWX) между нодами Kubernetes, что снижает стоимость инфраструктуры и повышает скорость доступа к файлам.
