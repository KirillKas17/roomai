import os
import shutil
from typing import BinaryIO
from providers.storage.base import BaseStorageProvider


class LocalStorageProvider(BaseStorageProvider):
    def __init__(self, base_dir: str = "data"):
        self.base_dir = os.path.abspath(base_dir)
        os.makedirs(self.base_dir, exist_ok=True)

    def _resolve_path(self, path: str) -> str:
        # Prevent path traversal attacks
        clean_path = path.replace("\\", "/").lstrip("/")
        while "../" in clean_path:
            clean_path = clean_path.replace("../", "")
        return os.path.join(self.base_dir, clean_path)

    async def save_file(self, path: str, content: BinaryIO) -> str:
        full_path = self._resolve_path(path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, "wb") as f:
            shutil.copyfileobj(content, f)
        return path

    async def get_file(self, path: str) -> BinaryIO:
        full_path = self._resolve_path(path)
        if not os.path.exists(full_path):
            raise FileNotFoundError(f"File not found in local storage: {path}")
        return open(full_path, "rb")

    async def delete_file(self, path: str) -> bool:
        full_path = self._resolve_path(path)
        if os.path.exists(full_path):
            os.remove(full_path)
            return True
        return False

    async def list_files(self, prefix: str) -> list[str]:
        target_dir = self._resolve_path(prefix)
        if not os.path.exists(target_dir) or not os.path.isdir(target_dir):
            return []
        
        files = []
        for root, _, filenames in os.walk(target_dir):
            for f in filenames:
                full_p = os.path.join(root, f)
                rel_p = os.path.relpath(full_p, self.base_dir)
                files.append(rel_p.replace("\\", "/"))
        return files
