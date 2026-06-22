# Навык: Интеграция биллинга и публикация в сторы (app_store_billing)

Этот навык описывает процессы интеграции мобильных платежей, реализации кредитной системы AI и подготовки приложений RoomAI к выпуску в Apple App Store и Google Play.

---

## 1. Требования App Store (iOS Readiness)

### А) Privacy Manifests и Разрешения
В соответствии с требованиями Apple, в проекте должен быть настроен файл `PrivacyInfo.xcprivacy`, декларирующий использование системных API (например, доступ к файловой системе, UserDefaults) и отслеживание пользователей.
* **Камера и Галерея:** Запрашивайте доступ только перед непосредственным использованием. Тексты описаний в `Info.plist` (`NSCameraUsageDescription`, `NSPhotoLibraryUsageDescription`) должны четко и вежливо объяснять, зачем это нужно (например, *"Разрешите доступ к галерее, чтобы загрузить фото комнаты для генерации дизайна"*).

### Б) Sign in with Apple
Поскольку в приложении будет реализована авторизация, Apple требует обязательной поддержки **Sign in with Apple**, если доступны другие сторонние методы входа (например, Google Auth).

### В) Встроенные покупки (IAP) и Подписки
Все продажи в приложении (кредиты на генерацию, VIP-подписки) на iOS должны идти строго через механизмы Apple In-App Purchase. Продажа через сторонние эквайринги (Stripe и др.) напрямую из iOS-приложения приведет к бану.

---

## 2. Требования Google Play (Android Readiness)

### А) Scoped Storage (Android 10+)
* Мобильное приложение не должно запрашивать широкие права `READ_EXTERNAL_STORAGE` / `WRITE_EXTERNAL_STORAGE`.
* Используйте Scoped Storage и стандартные системные Picker-ы (`FilePicker`, `ImagePicker`) для работы с медиафайлами.

### Б) Play Integrity API
* Для защиты от модифицированных (взломанных) APK и эмуляторов интегрируйте Google Play Integrity API. Бэкенд должен проверять токены целостности, присылаемые мобильным клиентом при критических операциях (например, при трате генерационных кредитов).

---

## 3. Интеграция платежей через RevenueCat

Для упрощения кроссплатформенного биллинга и аналитики подписок используется **RevenueCat SDK**.

### Архитектурный паттерн:
1. Мобильное приложение запрашивает доступные продукты (Offerings) через RevenueCat.
2. При совершении покупки RevenueCat SDK обрабатывает транзакцию со стором напрямую.
3. Бэкенд RoomAI получает события оплаты через **webhooks** от RevenueCat и синхронизирует состояние пользователя в БД.

### Алгоритм обработки вебхуков (FastAPI):
```python
from fastapi import APIRouter, Request, Header, HTTPException
from core.database.repository import UserRepository

router = APIRouter()

@router.post("/billing/revenuecat-webhook")
async def revenuecat_webhook(
    request: Request,
    authorization: str = Header(None)
):
    # Проверка секретного токена вебхука
    if authorization != settings.REVENUECAT_WEBHOOK_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
        
    payload = await request.json()
    event = payload.get("event", {})
    
    # Обработка событий подписки
    event_type = event.get("type")
    user_id = event.get("app_user_id")
    
    if event_type == "INITIAL_PURCHASE" or event_type == "RENEWAL":
        # Активация подписки или начисление кредитов
        await UserRepository.activate_subscription(user_id, event)
    elif event_type == "CANCELLATION" or event_type == "EXPIRATION":
        # Отключение подписки
        await UserRepository.deactivate_subscription(user_id)
        
    return {"status": "ok"}
```

---

## 4. Внутренняя кредитная система AI (AI Billing Engine)

Локальный запуск не требует оплаты, но при переходе в облако инференс на GPU стоит дорого. Система квот должна быть заложена на уровне архитектуры:

* **Модель транзакций:** Каждая генерация (инпейнт, SAM, апскейл) стоит определенное количество кредитов (Credits).
* **Списание кредитов:** Кредиты должны списываться с баланса пользователя в БД **до** отправки задачи в GPU-очередь (блокировка средств) и окончательно подтверждаться (списываться) после успешного завершения задачи.
* **Тарификация (GPU Cost Tracking):**
  * SAM / Depth estimation: 1 кредит.
  * SDXL Inpaint (768px, 30 шагов): 5 кредитов.
  * Flux Redesign: 10 кредитов.
* Если генерация завершилась сбоем (например, OOM на GPU или ошибка инференса), заблокированные кредиты должны автоматически возвращаться на баланс пользователя (механизм транзакционного возврата/roll back).
