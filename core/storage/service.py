import os
import shutil
from pathlib import Path
from typing import BinaryIO

from core.logging.logger import get_logger
from providers.storage.base import BaseStorageProvider

logger = get_logger()

class LocalStorageService(BaseStorageProvider):
    def __init__(self, base_path: str = "data"):
        self.base_path = Path(base_path)
        self._init_base_dir()

    def _init_base_dir(self) -> None:
        if not self.base_path.exists():
            self.base_path.mkdir(parents=True, exist_ok=True)
            logger.info(f"Initialized base storage directory: {self.base_path}")

    def get_project_path(self, project_id: str) -> Path:
        path = self.base_path / project_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    async def save_file(self, path: str, content: BinaryIO) -> str:
        full_path = self.base_path / path
        full_path.parent.mkdir(parents=True, exist_ok=True)
        
        with open(full_path, "wb") as f:
            shutil.copyfileobj(content, f)
            
        logger.info(f"Saved file to {full_path}")
        return str(path)

    async def get_file(self, path: str) -> BinaryIO:
        full_path = self.base_path / path
        if not full_path.exists():
            raise FileNotFoundError(f"File not found: {full_path}")
        
        return open(full_path, "rb")

    async def delete_file(self, path: str) -> bool:
        full_path = self.base_path / path
        if full_path.exists():
            full_path.unlink()
            logger.info(f"Deleted file {full_path}")
            return True
        return False

    async def list_files(self, prefix: str) -> list[str]:
        search_path = self.base_path / prefix
        if not search_path.exists():
            return []
        
        files = []
        for root, _, filenames in os.walk(search_path):
            for filename in filenames:
                rel_path = Path(root).relative_to(self.base_path) / filename
                files.append(str(rel_path))
        return files

    def resolve_asset_path(self, project_id: str, asset_type: str, filename: str) -> str:
        return f"{project_id}/{asset_type}/{filename}"

    def get_full_path(self, path: str) -> str:
        """Resolves a relative storage path to a full disk path."""
        if os.path.isabs(path):
            return path
        return str(self.base_path / path)
