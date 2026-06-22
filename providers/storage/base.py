from abc import ABC, abstractmethod
from typing import BinaryIO


class BaseStorageProvider(ABC):
    @abstractmethod
    async def save_file(self, path: str, content: BinaryIO) -> str:
        """Save file to storage and return public path or identifier."""
        pass

    @abstractmethod
    async def get_file(self, path: str) -> BinaryIO:
        """Retrieve file content from storage."""
        pass

    @abstractmethod
    async def delete_file(self, path: str) -> bool:
        """Delete file from storage."""
        pass

    @abstractmethod
    async def list_files(self, prefix: str) -> list[str]:
        """List files in storage with given prefix."""
        pass
