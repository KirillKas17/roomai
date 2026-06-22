import os
import pytest
import asyncio
from datetime import datetime, timedelta
from core.database.models import Asset
from core.storage.asset_manager import AssetManager
from core.queue.celery_app import run_assets_cleanup

@pytest.mark.asyncio
async def test_cleanup_assets_logic(db_session):
    """ПРОВЕРКА CLEANUP LOGIC: Удаление старых ассетов напрямую через асинхронную логику."""
    asset_mgr = AssetManager.get_instance()

    # 1. Создаем "старый" ассет в БД и файл на диске
    old_date = datetime.utcnow() - timedelta(days=5)
    asset_id = "old_mask_123"
    uri = f"asset://system/masks/2026/01/01/mask_{asset_id}.png"
    local_path = asset_mgr.get_local_path(uri)

    os.makedirs(os.path.dirname(local_path), exist_ok=True)
    with open(local_path, "wb") as f:
        f.write(b"fake mask data")

    db_asset = Asset(
        id=asset_id,
        type="mask",
        path=uri,
        created_at=old_date
    )
    db_session.add(db_asset)
    await db_session.commit()

    # 2. Запускаем логику очистки напрямую
    await run_assets_cleanup()

    # 3. Проверяем результат
    assert not os.path.exists(local_path), f"Файл {local_path} должен быть удален"

    # Проверяем БД через новую сессию
    from core.database.session import AsyncSessionLocal
    from sqlalchemy import select
    async with AsyncSessionLocal() as session:
        res = await session.execute(select(Asset).where(Asset.id == asset_id))
        assert res.scalars().first() is None, "Запись в БД должна быть удалена"
