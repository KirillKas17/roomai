import os
import time
import pytest
import shutil
from pathlib import Path
import io
import uuid
from datetime import datetime
from unittest.mock import MagicMock

from core.storage.asset_manager import AssetManager
from core.storage.asset_storage_adapter import LocalFilesystemAssetStorage
from core.storage.garbage_collector import StorageGarbageCollector
from core.database.models import Asset as DBAsset, Version as DBVersion, Task as DBTask, Project as DBProject
from api.dto.models import AssetDTO, AssetType

@pytest.fixture
def temp_storage_root(tmp_path):
    # Создаем временную директорию для тестов хранилища
    storage_dir = tmp_path / "storage_data"
    storage_dir.mkdir()
    yield storage_dir
    # Очищаем после теста
    if storage_dir.exists():
        shutil.rmtree(storage_dir)

@pytest.mark.asyncio
async def test_path_traversal_protection(temp_storage_root):
    """
    Проверяет, что AssetManager блокирует любые попытки Path Traversal,
    выходящие за пределы storage_root.
    """
    # Инициализируем AssetManager с временным storage_root
    manager = AssetManager.get_instance()
    original_root = manager.storage_root
    manager.storage_root = temp_storage_root

    # Мокаем gettempdir, чтобы он возвращал папку внутри temp_storage_root.
    # Это гарантирует, что пути вроде "../outside_file.png" выйдут за пределы
    # разрешенных и бросят ValueError.
    import tempfile
    import unittest.mock as mock
    mock_temp = os.path.abspath(str(temp_storage_root / "temp"))

    with mock.patch("tempfile.gettempdir", return_value=mock_temp):
        try:
            # Пытаемся обратиться к файлу вне storage_root через relative URI
            bad_uris = [
                "asset://project/../../etc/passwd",
                "asset://project/123/../../../../secret.txt",
                "/data/../../../../etc/shadow",
                "../../../../outside_file.png",
                # Абсолютный путь вне storage_root (за исключением temp_dir, который разрешен)
                "C:/Windows/System32/cmd.exe" if os.name == "nt" else "/etc/passwd"
            ]

            for uri in bad_uris:
                with pytest.raises(ValueError, match="Security violation|Invalid path"):
                    manager._resolve_uri(uri)
        finally:
            # Восстанавливаем оригинальный storage_root
            manager.storage_root = original_root

@pytest.mark.asyncio
async def test_multipart_upload_workflow(temp_storage_root):
    """
    Проверяет весь жизненный цикл multipart-загрузки ассетов:
    start -> upload_parts -> complete.
    """
    adapter = LocalFilesystemAssetStorage(temp_storage_root)
    key = "asset://project/test-project/images/multipart_image.png"

    # 1. Начинаем сессию
    upload_id = await adapter.start_multipart_upload(key)
    assert upload_id is not None
    assert len(upload_id) > 0

    # 2. Загружаем 3 части
    part1_data = b"Part 1 data. "
    part2_data = b"Part 2 data. "
    part3_data = b"Part 3 final."

    etag1 = await adapter.upload_part(key, upload_id, 1, part1_data)
    etag2 = await adapter.upload_part(key, upload_id, 2, part2_data)
    etag3 = await adapter.upload_part(key, upload_id, 3, part3_data)

    assert etag1 and etag2 and etag3

    # 3. Завершаем загрузку
    parts = [(1, etag1), (2, etag2), (3, etag3)]
    final_key = await adapter.complete_multipart_upload(key, upload_id, parts)
    assert final_key == key

    # 4. Проверяем собранный файл
    exists = await adapter.asset_exists(key)
    assert exists

    stream = await adapter.load_asset(key)
    content = stream.read()
    stream.close()

    assert content == part1_data + part2_data + part3_data

@pytest.mark.asyncio
async def test_write_failure_simulation(temp_storage_root):
    """
    Симулирует ошибку записи (например, нет места на диске или прав доступа)
    и проверяет устойчивость к сбоям.
    """
    adapter = LocalFilesystemAssetStorage(temp_storage_root)
    key = "asset://project/test-project/images/failed_file.png"

    # Мокаем mkdir для симуляции сбоя ФС (например, PermissionError)
    import unittest.mock as mock
    with mock.patch("pathlib.Path.mkdir", side_effect=OSError("Disk full or permission denied")):
        with pytest.raises(OSError, match="Disk full or permission denied"):
            await adapter.save_asset(key, b"Some data")

@pytest.mark.asyncio
async def test_garbage_collector_lifecycle(db_session, temp_storage_root):
    """
    Проверяет логику StorageGarbageCollector.
    Сироты старше 10 минут должны быть удалены.
    Зарегистрированные в БД файлы или файлы моложе 10 минут должны остаться.
    """
    # Инициализируем папки внутри временного корня
    masks_dir = temp_storage_root / "masks"
    results_dir = temp_storage_root / "results"
    masks_dir.mkdir(parents=True, exist_ok=True)
    results_dir.mkdir(parents=True, exist_ok=True)

    # 1. Создаем файлы на диске
    now = time.time()
    old_time = now - 700.0  # >10 минут назад
    new_time = now - 100.0  # <10 минут назад

    # Файл 1: Сирота, старый (должен быть удален)
    orphan_old_path = results_dir / "orphan_old.png"
    orphan_old_path.write_bytes(b"old orphan content")
    os.utime(orphan_old_path, (old_time, old_time))

    # Файл 2: Сирота, новый (должен остаться из-за min_age)
    orphan_new_path = results_dir / "orphan_new.png"
    orphan_new_path.write_bytes(b"new orphan content")
    os.utime(orphan_new_path, (new_time, new_time))

    # Файл 3: Зарегистрирован в Asset, старый (должен остаться)
    registered_old_path = results_dir / "registered_old.png"
    registered_old_path.write_bytes(b"registered old content")
    os.utime(registered_old_path, (old_time, old_time))

    db_asset = DBAsset(
        id=str(uuid.uuid4()),
        task_id=None,
        type=AssetType.RESULT.value,
        path="results/registered_old.png",
        metadata_json={},
        created_at=datetime.utcnow()
    )
    db_session.add(db_asset)

    # Файл 4: Зарегистрирован в Version (в artifacts), старый (должен остаться)
    version_artifact_path = results_dir / "version_art.png"
    version_artifact_path.write_bytes(b"version art content")
    os.utime(version_artifact_path, (old_time, old_time))

    project_id = str(uuid.uuid4())
    db_session.add(DBProject(id=project_id, name="Test Storage GC Project"))
    await db_session.commit()

    db_version = DBVersion(
        id=str(uuid.uuid4()),
        project_id=project_id,
        task_id=str(uuid.uuid4()),
        parent_id=None,
        version_number=1,
        name="v1",
        config_snapshot={},
        artifacts=[{"path": f"results/version_art.png", "asset_type": "generated"}],
        thumbnail_url=None,
        scene_state={}
    )
    db_session.add(db_version)

    # Файл 5: Зарегистрирован в Task (в payload mask_path), старый (должен остаться)
    task_mask_path = masks_dir / "task_mask.png"
    task_mask_path.write_bytes(b"task mask content")
    os.utime(task_mask_path, (old_time, old_time))

    db_task = DBTask(
        id=str(uuid.uuid4()),
        project_id=project_id,
        status="completed",
        payload={"mask_path": f"masks/task_mask.png"},
        result={},
        trace_id="trace-gc-test"
    )
    db_session.add(db_task)
    await db_session.commit()

    # 2. Запускаем сборщик мусора
    # Передаем фабрику сессий, которая возвращает обертку над текущей сессией
    # pytest использует db_session как фикстуру с открытой транзакцией
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def mock_session_factory():
        yield db_session

    gc = StorageGarbageCollector(mock_session_factory, storage_root=str(temp_storage_root))
    
    # Запускаем GC с порогом 600 секунд (10 минут)
    deleted = await gc.collect_garbage(min_age_seconds=600.0)

    # Проверяем, что удален ровно 1 файл (orphan_old_path)
    assert deleted == 1
    assert not orphan_old_path.exists()
    assert orphan_new_path.exists()
    assert registered_old_path.exists()
    assert version_artifact_path.exists()
    assert task_mask_path.exists()
