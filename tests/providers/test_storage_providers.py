import io
import os
import shutil
import pytest
from providers.storage.local_provider import LocalStorageProvider
from providers.storage.s3_provider import S3StorageProvider


def test_local_storage_provider_lifecycle():
    test_dir = "tests/test_data_storage"
    provider = LocalStorageProvider(base_dir=test_dir)
    retrieved = None

    try:
        # 1. Save
        test_content = io.BytesIO(b"Hello RoomAI Storage!")
        path = "projects/test_proj/file.txt"
        
        # We run it synchronously for simplicity in tests
        import asyncio
        loop = asyncio.get_event_loop()
        saved_path = loop.run_until_complete(provider.save_file(path, test_content))
        assert saved_path == path

        # 2. Get
        retrieved = loop.run_until_complete(provider.get_file(path))
        assert retrieved.read() == b"Hello RoomAI Storage!"
        retrieved.close()
        retrieved = None

        # 3. List
        files = loop.run_until_complete(provider.list_files("projects/test_proj"))
        assert path in files or "projects/test_proj/file.txt" in files

        # 4. Delete
        deleted = loop.run_until_complete(provider.delete_file(path))
        assert deleted is True

        # Verify deleted
        with pytest.raises(FileNotFoundError):
            loop.run_until_complete(provider.get_file(path))

    finally:
        if retrieved is not None:
            try:
                retrieved.close()
            except Exception:
                pass
        # Cleanup
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir)


def test_s3_storage_provider_fallback():
    # If S3 is not configured, it should fall back to local storage
    test_dir = "tests/test_data_s3_fallback"
    provider = S3StorageProvider(bucket_name=None, local_fallback_dir=test_dir)
    assert provider.use_s3 is False
    retrieved = None

    try:
        import asyncio
        loop = asyncio.get_event_loop()

        # Test fallback save
        test_content = io.BytesIO(b"Hello S3 Fallback!")
        path = "fallback_test.txt"
        saved_path = loop.run_until_complete(provider.save_file(path, test_content))
        assert saved_path == path

        # Test fallback get
        retrieved = loop.run_until_complete(provider.get_file(path))
        assert retrieved.read() == b"Hello S3 Fallback!"
        retrieved.close()
        retrieved = None

        # Test fallback delete
        deleted = loop.run_until_complete(provider.delete_file(path))
        assert deleted is True

    finally:
        if retrieved is not None:
            try:
                retrieved.close()
            except Exception:
                pass
        # Cleanup
        if os.path.exists(test_dir):
            shutil.rmtree(test_dir)
