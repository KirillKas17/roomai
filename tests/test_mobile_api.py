import io
import os
import uuid
import pytest
from httpx import AsyncClient, ASGITransport
from PIL import Image
import numpy as np

from main import app
from core.config.loader import get_config
from core.events.dispatcher import EventDispatcher
from core.queue.manager import TaskQueue

def get_test_image_bytes():
    """Генерирует тестовое изображение размером 1200x1200px для проверки сжатия"""
    img = Image.fromarray(np.zeros((1200, 1200, 3), dtype=np.uint8))
    out = io.BytesIO()
    img.save(out, format="JPEG")
    out.seek(0)
    return out.read()

@pytest.fixture(autouse=True)
def setup_test_app_state():
    """Инициализирует состояние приложения и включает mock_mode для тестов"""
    config = get_config()
    orig_mock = config.get("app.mock_mode")
    config.config_dict["app"]["mock_mode"] = True

    dispatcher = EventDispatcher()
    app.state.event_dispatcher = dispatcher
    app.state.task_queue = TaskQueue(dispatcher)

    yield

    config.config_dict["app"]["mock_mode"] = orig_mock

@pytest.mark.asyncio
async def test_mobile_upload():
    """Тестирует мобильную загрузку сжатого изображения"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        image_bytes = get_test_image_bytes()
        files = {"file": ("test_large.jpg", image_bytes, "image/jpeg")}

        # Тест с включенным сжатием (compress=True, max_dimension=1024)
        response = await ac.post(
            "/api/v1/mobile/upload?compress=true&max_dimension=1024",
            files=files
        )
        assert response.status_code == 200
        data = response.json()
        assert "path" in data
        assert "storage_path" in data

        # Проверяем, что размер сохраненного изображения действительно уменьшился
        from core.storage.asset_manager import AssetManager
        asset_manager = AssetManager.get_instance()
        local_path = asset_manager._resolve_uri(data["storage_path"])

        assert os.path.exists(local_path)
        img = Image.open(local_path)
        assert max(img.size) == 1024

@pytest.mark.asyncio
async def test_mobile_task_lifecycle(db_session):
    """Тестирует полный цикл мобильной задачи: создание, проверка статуса"""
    # Регистрируем SAM и Classifier провайдеры для прохождения тестов
    from core.providers.registry import ProviderRegistry, ProviderType
    from providers.vision.sam_provider import SAMProvider
    from providers.vision.scene_classifier_provider import SceneClassifierProvider

    registry = ProviderRegistry.get_instance()
    if "sam" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "sam", SAMProvider())
    if "classifier" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        project_id = str(uuid.uuid4())

        # 1. Создаем мобильную задачу генерации
        request_payload = {
            "user_id": "test_user_123",
            "project_id": project_id,
            "prompt": "Make this room minimalist style",
            "image_path": "uploads/smoke_redesign.jpg",
            "preset": "balanced",
            "style": "minimalist"
        }

        response = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
        assert response.status_code == 200
        task_data = response.json()
        assert "task_id" in task_data
        assert task_data["status"] == "pending"

        task_id = task_data["task_id"]

        # 2. Получаем компактный мобильный статус задачи
        status_response = await ac.get(f"/api/v1/mobile/tasks/{task_id}/status")
        assert status_response.status_code == 200
        status_data = status_response.json()
        assert "task_id" in status_data
        assert status_data["status"] in ["pending", "processing", "completed"]
        assert "progress" in status_data
        assert "result_image_url" in status_data

@pytest.mark.asyncio
async def test_mobile_mask_optimize():
    """Тестирует SAM-оптимизацию маски по координатам кликов"""
    # Убедимся, что SAMProvider зарегистрирован
    from core.providers.registry import ProviderRegistry, ProviderType
    from providers.vision.sam_provider import SAMProvider
    registry = ProviderRegistry.get_instance()
    if "sam" not in registry.list_providers(ProviderType.VISION):
        registry.register(ProviderType.VISION, "sam", SAMProvider())

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        # Создадим тестовое изображение в data
        from core.storage.asset_manager import AssetManager
        asset_manager = AssetManager.get_instance()
        test_img_uri = asset_manager.create_uri(None, "uploads", "jpg")
        local_path = asset_manager._resolve_uri(test_img_uri)
        local_path.parent.mkdir(parents=True, exist_ok=True)

        img = Image.fromarray(np.zeros((384, 384, 3), dtype=np.uint8))
        img.save(local_path)

        public_url = asset_manager.get_public_url(test_img_uri)

        request_payload = {
            "image_path": public_url,
            "points": [[100.0, 100.0], [200.0, 200.0]],
            "labels": [1, 0]
        }

        # В режиме mock_mode SAMProvider вернет фиктивную маску
        response = await ac.post("/api/v1/mobile/masks/optimize", json=request_payload)
        assert response.status_code == 200
        data = response.json()
        assert "mask_path" in data
        assert "storage_path" in data

        # Очистим тестовый файл
        if os.path.exists(local_path):
            os.remove(local_path)


@pytest.mark.asyncio
async def test_color_extraction_integration():
    """Тестирует извлечение точного цвета маскированного региона в ручках segment и select_object"""
    from core.storage.asset_manager import AssetManager
    asset_manager = AssetManager.get_instance()

    test_img_uri = asset_manager.create_uri(None, "uploads", "png")
    local_path = asset_manager._resolve_uri(test_img_uri)
    local_path.parent.mkdir(parents=True, exist_ok=True)

    # Создаем изображение, где левая половина красная (255, 0, 0), правая синяя (0, 0, 255)
    img_data = np.zeros((100, 100, 3), dtype=np.uint8)
    img_data[:, :50] = [255, 0, 0] # красный
    img_data[:, 50:] = [0, 0, 255] # синий

    img = Image.fromarray(img_data)
    img.save(local_path, format="PNG")

    # Создадим маску, покрывающую только левую (красную) часть
    test_mask_uri = asset_manager.create_uri(None, "masks", "png")
    mask_local_path = asset_manager._resolve_uri(test_mask_uri)
    mask_local_path.parent.mkdir(parents=True, exist_ok=True)

    mask_data = np.zeros((100, 100), dtype=np.uint8)
    mask_data[:, :50] = 255 # покрывает только красный регион
    mask_img = Image.fromarray(mask_data)
    mask_img.save(mask_local_path)

    # Проверяем напрямую функцию extract_masked_color
    from api.routes.vision import extract_masked_color
    color_hex, color_rgb = extract_masked_color(str(local_path), str(mask_local_path))
    assert color_hex == "#ff0000"
    assert color_rgb == [255, 0, 0]

    # Очистим файлы
    if os.path.exists(local_path):
        os.remove(local_path)
    if os.path.exists(mask_local_path):
        os.remove(mask_local_path)


@pytest.mark.asyncio
async def test_mobile_billing_flows(db_session):
    """Тестирует эндпоинты биллинга и лимитов для мобильных устройств"""
    from core.database.models import PricingPlanDB
    # 0. Seed pricing plans
    default_plans = [
        PricingPlanDB(id="roomai_pro_monthly", name="RoomAI PRO - 1 месяц", price_rub=490, credits_amount=50, is_subscription=1),
        PricingPlanDB(id="roomai_pro_yearly", name="RoomAI PRO - 1 год", price_rub=4490, credits_amount=750, is_subscription=1)
    ]
    db_session.add_all(default_plans)
    await db_session.commit()

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        user_id = f"user_{uuid.uuid4()}"

        # 1. Проверяем статус нового пользователя (должен иметь 3 бесплатных генерации)
        status_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
        assert status_res.status_code == 200
        status_data = status_res.json()
        assert status_data["user_id"] == user_id
        assert status_data["is_pro"] is False
        assert status_data["free_generations_left"] == 3

        # 2. Проверяем paywall конфиг
        paywall_res = await ac.get("/api/v1/mobile/billing/paywall")
        assert paywall_res.status_code == 200
        paywall_data = paywall_res.json()
        assert paywall_data["show_paywall"] is True
        assert len(paywall_data["products"]) == 2

        # 3. Верифицируем покупку
        verify_payload = {
            "user_id": user_id,
            "purchase_id": f"purchase_{uuid.uuid4()}",
            "product_id": "roomai_pro_monthly",
            "purchase_token": "token_123"
        }
        verify_res = await ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
        assert verify_res.status_code == 200
        verify_data = verify_res.json()
        assert verify_data["is_pro"] is True
        assert verify_data["expires_at"] is not None

        # 4. Проверяем дубликат от того же пользователя (идемпотентный успех 200 OK)
        dup_res = await ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
        assert dup_res.status_code == 200

        # 4b. Проверяем дубликат от другого пользователя (ошибка 400 Bad Request)
        verify_payload_other = {**verify_payload, "user_id": "other_user_123"}
        dup_res_other = await ac.post("/api/v1/mobile/billing/verify", json=verify_payload_other)
        assert dup_res_other.status_code == 400

@pytest.mark.asyncio
async def test_mobile_billing_limits_enforced(db_session):
    """Тестирует лимиты бесплатных генераций"""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        user_id = f"user_limit_{uuid.uuid4()}"
        project_id = str(uuid.uuid4())

        # Зарегистрируем SAM и Classifier для прохождения тестов
        from core.providers.registry import ProviderRegistry, ProviderType
        from providers.vision.sam_provider import SAMProvider
        from providers.vision.scene_classifier_provider import SceneClassifierProvider

        registry = ProviderRegistry.get_instance()
        if "sam" not in registry.list_providers(ProviderType.VISION):
            registry.register(ProviderType.VISION, "sam", SAMProvider())
        if "classifier" not in registry.list_providers(ProviderType.VISION):
            registry.register(ProviderType.VISION, "classifier", SceneClassifierProvider())

        # 1. Сначала инициализируем подписку в тестовом режиме, чтобы получить 3 бесплатных генерации
        config = get_config()
        orig_env = config.get("app.env")
        config.config_dict["app"]["env"] = "testing"
        try:
            init_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
            assert init_res.status_code == 200
            assert init_res.json()["free_generations_left"] == 3
        finally:
            config.config_dict["app"]["env"] = orig_env

        # 2. Включаем режим production для списания баланса
        config.config_dict["app"]["env"] = "production"
        try:
            request_payload = {
                "user_id": user_id,
                "project_id": project_id,
                "prompt": "Minimalist style",
                "image_path": "uploads/smoke_redesign.jpg",
                "preset": "balanced",
                "style": "minimalist"
            }

            # 1-я генерация: лимит уменьшается с 3 до 2
            r1 = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
            assert r1.status_code == 200

            # 2-я генерация: лимит уменьшается с 2 до 1
            r2 = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
            assert r2.status_code == 200

            # 3-я генерация: лимит уменьшается с 1 до 0
            r3 = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
            assert r3.status_code == 200

            # 4-я генерация: лимит исчерпан -> 402 Payment Required
            r4 = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
            assert r4.status_code == 402
            assert "Paywall" in r4.json()["detail"]
        finally:
            config.config_dict["app"]["env"] = orig_env


@pytest.mark.asyncio
async def test_p0_blockers_verification_prod(db_session):
    """
    Верифицирует исправление четырех P0-блокировщиков в продакшен-режиме:
    1. Debug API: отключен в проде (возвращает 404).
    2. Credit Farming: новый анонимный UUID получает 0 кредитов.
    3. RuStore Billing: возвращает 403 при отсутствии валидной интеграции.
    4. Refund +1000: при отмене возвращает ровно +1 кредит, а не +1000.
    """
    from core.database.models import UserSubscriptionDB, Task as DBTask
    from api.dto.models import TaskStatus, PipelineStage
    import uuid

    import os
    orig_env_var = os.environ.get("APP_ENV")
    os.environ["APP_ENV"] = "production"
    config = get_config()
    orig_env = config.get("app.env")

    # Включаем production окружение ДО создания приложения
    config.config_dict["app"]["env"] = "production"
    
    from main import create_app
    prod_app = create_app()
    from core.events.dispatcher import EventDispatcher
    from core.queue.manager import TaskQueue
    prod_app.state.event_dispatcher = EventDispatcher()
    prod_app.state.task_queue = TaskQueue(prod_app.state.event_dispatcher)
    
    transport = ASGITransport(app=prod_app)
    
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        try:
            # --- 1. ВЕРИФИКАЦИЯ P0.1 (Debug API) ---
            # Отладочные роуты debug.router должны возвращать 404 (не зарегистрированы в проде)
            debug_payload = {
                "image_path": "uploads/img.jpg",
                "mask_path": "masks/mask.png",
                "prompt": "test"
            }
            debug_res = await ac.post("/api/v1/debug/simple_inpaint", json=debug_payload)
            assert debug_res.status_code == 404

            # --- 2. ВЕРИФИКАЦИЯ P0.2 (Credit Farming) ---
            # Новый анонимный пользователь должен получить 0 бесплатных кредитов в проде
            user_id = f"prod_user_{uuid.uuid4()}"
            status_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
            assert status_res.status_code == 200
            assert status_res.json()["free_generations_left"] == 0

            # --- 3. ВЕРИФИКАЦИЯ P0.3 (RuStore Billing Bypass) ---
            # Запрос верификации фейковой покупки в проде должен завершаться с ошибкой 403
            verify_payload = {
                "user_id": user_id,
                "purchase_id": f"purchase_{uuid.uuid4()}",
                "product_id": "roomai_pro_monthly",
                "purchase_token": "fraud_token_123"
            }
            verify_res = await ac.post("/api/v1/mobile/billing/verify", json=verify_payload)
            assert verify_res.status_code == 403

            # --- 4. ВЕРИФИКАЦИЯ P0.4 (Refund Gives +1000 Credits) ---
            # Вручную начислим 2 кредита пользователю, чтобы он мог отправить задачу
            from sqlalchemy import update
            await db_session.execute(
                update(UserSubscriptionDB)
                .where(UserSubscriptionDB.user_id == user_id)
                .values(free_generations_left=2)
            )
            await db_session.commit()

            # Сбрасываем кэш, так как он закешировал 0 при предыдущем вызове status_res
            from core.cache.service import MemoryCache
            await MemoryCache.get_instance().delete(f"user_sub:{user_id}")

            # Убедимся, что баланс обновился
            status_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
            assert status_res.json()["free_generations_left"] == 2

            # Создаем задачу генерации (списывается 1 кредит)
            project_id = str(uuid.uuid4())
            request_payload = {
                "user_id": user_id,
                "project_id": project_id,
                "prompt": "Minimalist style",
                "image_path": "uploads/smoke_redesign.jpg",
                "preset": "balanced",
                "style": "minimalist"
            }
            create_res = await ac.post("/api/v1/mobile/tasks/generate", json=request_payload)
            assert create_res.status_code == 200
            task_id = create_res.json()["task_id"]

            # Проверяем, что списание сработало (баланс уменьшился с 2 до 1)
            status_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
            assert status_res.json()["free_generations_left"] == 1

            # Отменяем задачу
            cancel_res = await ac.post(f"/api/v1/mobile/tasks/{task_id}/cancel")
            assert cancel_res.status_code == 200

            # Проверяем баланс после отмены. Он должен увеличиться ровно на 1 (вернуться к 2), а не на 1000
            status_res = await ac.get(f"/api/v1/mobile/billing/status?user_id={user_id}")
            assert status_res.json()["free_generations_left"] == 2

        finally:
            if orig_env_var is not None:
                os.environ["APP_ENV"] = orig_env_var
            else:
                os.environ.pop("APP_ENV", None)
            config.config_dict["app"]["env"] = orig_env
