import uuid

from api.dto.models import AssetDTO, AssetType
from core.logging.logger import get_logger

logger = get_logger()

class ArtifactRegistry:
    """
    Registry for artifacts, metadata, and asset linking.
    Binds assets to tasks and eventually to versions.
    """
    _instance: "ArtifactRegistry | None" = None

    def __init__(self):
        self._artifacts: dict[str, AssetDTO] = {}

    @classmethod
    def get_instance(cls) -> "ArtifactRegistry":
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    async def register_artifact(
        self,
        task_id: str,
        asset_type: AssetType,
        path: str,
        metadata: dict | None = None
    ) -> AssetDTO:
        """
        Registers a new artifact in the system.
        """
        asset_id = str(uuid.uuid4())
        asset = AssetDTO(
            id=asset_id,
            task_id=str(task_id),
            type=asset_type,
            path=path,
            metadata=metadata or {}
        )
        self._artifacts[asset_id] = asset
        logger.info(
            f"Registered artifact {asset_id} of type {asset_type} at {path} "
            f"for task {task_id}"
        )
        return asset

    def get_artifact(self, asset_id: str) -> AssetDTO | None:
        """
        Retrieves an artifact by its ID.
        """
        return self._artifacts.get(str(asset_id))

    def list_task_artifacts(self, task_id: str) -> list[AssetDTO]:
        """
        Lists all artifacts associated with a specific task.
        """
        tid_str = str(task_id)
        return [a for a in self._artifacts.values() if str(a.task_id) == tid_str]

    def bind_to_version(self, version_id: str, asset_ids: list[str]):
        """
        Binds a set of assets to a version.
        In this implementation, the binding is mostly logical as VersionDTO
        holds the artifacts, but this could update a database in the future.
        """
        logger.info(f"Binding {len(asset_ids)} assets to version {version_id}")
        # In-memory implementation doesn't need explicit binding here if VersionDTO
        # already contains them.
        pass
