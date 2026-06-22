import os
import shutil
import uuid
from pathlib import Path
from typing import BinaryIO, Union, List, Tuple

from core.config.loader import get_config
from core.logging.logger import get_logger
from core.storage.asset_storage_adapter import AssetStorageAdapter, LocalFilesystemAssetStorage

logger = get_logger()

class AssetManager:
    """
    Abstracts physical storage. URIs follow the format:
    asset://project/{project_id}/{asset_type}/{filename}
    """
    _instance = None

    def __init__(self):
        self.config = get_config()
        # Anchor storage root to project directory
        project_root = Path(__file__).parent.parent.parent
        config_root = self.config.get("storage.root", "./data")

        if config_root.startswith("./"):
            self.storage_root = (project_root / config_root[2:]).absolute()
        else:
            self.storage_root = Path(config_root).absolute()

        self.storage_root.mkdir(parents=True, exist_ok=True)

        # Initialize storage adapter based on configuration
        provider = self.config.get("storage.provider", "local").lower()
        if provider == "s3":
            bucket_name = self.config.get("storage.s3.bucket_name") or self.config.get("s3.bucket_name") or "roomai-assets"
            region_name = self.config.get("storage.s3.region_name") or self.config.get("s3.region_name") or "us-east-1"
            endpoint_url = self.config.get("storage.s3.endpoint_url") or self.config.get("s3.endpoint_url")
            from core.storage.asset_storage_adapter import S3AssetStorage
            self.storage_adapter = S3AssetStorage(
                bucket_name=bucket_name,
                region_name=region_name,
                endpoint_url=endpoint_url
            )
        elif provider == "r2":
            account_id = self.config.get("storage.r2.account_id") or self.config.get("r2.account_id")
            bucket_name = self.config.get("storage.r2.bucket_name") or self.config.get("r2.bucket_name") or "roomai-assets"
            from core.storage.asset_storage_adapter import CloudflareR2Storage
            self.storage_adapter = CloudflareR2Storage(
                account_id=account_id,
                bucket_name=bucket_name
            )
        else:
            self.storage_adapter = LocalFilesystemAssetStorage(self.storage_root)

        logger.info(f"AssetManager initialized with storage root: {self.storage_root} and adapter {type(self.storage_adapter).__name__}")

    @classmethod
    def get_instance(cls) -> 'AssetManager':
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    def _resolve_uri(self, uri: str) -> Path:
        if not uri:
            return self.storage_root

        # Handle public URLs sent back from frontend
        if uri.startswith("/data/"):
            relative_path = uri[6:].lstrip("/").replace("\\", "/")
            while relative_path.startswith("data/"):
                relative_path = relative_path[len("data/") :]
            resolved = (self.storage_root / relative_path).resolve()
        elif uri.startswith("asset://"):
            # asset://project/{id}/type/name
            parts = uri.replace("asset://", "").split("/")
            if parts[0] == "project" and len(parts) >= 3:
                project_id = parts[1]
                relative_path = "/".join(parts[2:])
                resolved = (self.storage_root / "projects" / project_id / relative_path).resolve()
            elif parts[0] == "system":
                relative_path = "/".join(parts[1:])
                resolved = (self.storage_root / "system" / relative_path).resolve()
            else:
                resolved = (self.storage_root / "/".join(parts)).resolve()
        else:
            if os.path.isabs(uri):
                resolved = Path(uri).resolve()
            else:
                normalized = uri.replace("\\", "/")
                if normalized.startswith("./"):
                    normalized = normalized[2:]
                elif normalized.startswith("/"):
                    normalized = normalized[1:]
                
                if normalized.startswith("data/"):
                    normalized = normalized[len("data/") :]
                resolved = (self.storage_root / normalized).resolve()

        # PRODUCTION SECURITY: Strict Path Traversal Protection
        try:
            import tempfile
            temp_dir = os.path.abspath(tempfile.gettempdir())
            resolved_str = str(resolved.resolve())
            storage_root_str = str(self.storage_root.resolve())

            if not (resolved_str.startswith(storage_root_str) or resolved_str.startswith(temp_dir)):
                logger.error(f"SECURITY ALERT: Path traversal attempt blocked! URI: {uri} -> Resolved: {resolved}")
                raise ValueError("Security violation: Path outside storage root")
        except Exception as e:
            if isinstance(e, ValueError) and "Security violation" in str(e):
                raise
            logger.error(f"Error validating path security for {uri}: {e}")
            raise ValueError("Invalid path")

        return resolved

    async def save_asset(self, uri: str, content: BinaryIO) -> str:
        """Saves content to the specified URI via storage adapter."""
        return await self.storage_adapter.save_asset(uri, content)

    def save_bytes(self, uri: str, data: bytes) -> str:
        """Saves byte data synchronously (for compatibility)."""
        # Under the hood we use a helper or adapter's sync call if possible.
        # To keep it compatible and simple, we run it on local path or call adapter synchronously.
        full_path = self._resolve_uri(uri)
        full_path.parent.mkdir(parents=True, exist_ok=True)
        with open(full_path, "wb") as f:
            f.write(data)
        logger.info(f"Saved asset bytes: {uri}")
        return uri

    async def save_bytes_async(self, uri: str, data: bytes) -> str:
        """Saves byte data asynchronously via storage adapter."""
        return await self.storage_adapter.save_asset(uri, data)

    async def get_asset(self, uri: str) -> BinaryIO:
        """Loads and returns the asset as a binary stream."""
        return await self.storage_adapter.load_asset(uri)

    async def delete_asset(self, uri: str) -> None:
        """Deletes the asset."""
        await self.storage_adapter.delete_asset(uri)

    async def asset_exists(self, uri: str) -> bool:
        """Checks if the asset exists."""
        return await self.storage_adapter.asset_exists(uri)

    async def generate_presigned_url(self, uri: str, mode: str = "read", expiry: int = 3600) -> str:
        """Generates a presigned URL for downloading or uploading the asset."""
        return await self.storage_adapter.generate_presigned_url(uri, mode, expiry)

    async def verify_checksum(self, uri: str, expected_checksum: str) -> bool:
        """Verifies the asset's SHA256 checksum."""
        return await self.storage_adapter.verify_checksum(uri, expected_checksum)

    async def start_multipart_upload(self, uri: str) -> str:
        """Starts a multipart upload session and returns an upload ID."""
        return await self.storage_adapter.start_multipart_upload(uri)

    async def upload_part(self, uri: str, upload_id: str, part_number: int, content: bytes) -> str:
        """Uploads a part of a multipart asset and returns its hash/ETag."""
        return await self.storage_adapter.upload_part(uri, upload_id, part_number, content)

    async def complete_multipart_upload(self, uri: str, upload_id: str, parts: List[Tuple[int, str]]) -> str:
        """Completes the multipart upload session."""
        from typing import List, Tuple
        return await self.storage_adapter.complete_multipart_upload(uri, upload_id, parts)

    async def sync_to_cloud_async(self, uri: str, cloud_storage: AssetStorageAdapter) -> str:
        """
        Background upload sync: copies local asset to the specified cloud storage adapter.
        """
        # Load local asset
        local_stream = await self.get_asset(uri)
        content_bytes = local_stream.read()
        local_stream.close()

        # Save to cloud
        cloud_uri = await cloud_storage.save_asset(uri, content_bytes)
        logger.info(f"[AssetManager] Synced asset {uri} to cloud storage {type(cloud_storage).__name__} (Cloud URI: {cloud_uri})")
        return cloud_uri

    async def ensure_local(self, uri: str) -> str:
        """
        Ensures the asset is available on the local filesystem.
        If using cloud storage (S3/R2) and the file is missing locally, it will be downloaded.
        Returns the absolute local path.
        """
        if not uri:
            return ""

        full_path = self._resolve_uri(uri)
        if full_path.exists():
            return str(full_path.absolute())

        # If not local and we are in S3/R2 mode, download it
        provider = self.config.get("storage.provider", "local").lower()
        if provider in ("s3", "r2"):
            logger.info(f"Asset {uri} missing locally. Downloading from {provider}...")
            try:
                stream = await self.get_asset(uri)
                full_path.parent.mkdir(parents=True, exist_ok=True)

                def write_sync():
                    with open(full_path, "wb") as f:
                        shutil.copyfileobj(stream, f)
                    stream.close()

                await asyncio.to_thread(write_sync)
                logger.info(f"Asset {uri} downloaded successfully to {full_path}")
                return str(full_path.absolute())
            except Exception as e:
                logger.error(f"Failed to download asset {uri} from cloud: {e}")
                raise FileNotFoundError(f"Asset {uri} could not be retrieved from cloud storage.")

        raise FileNotFoundError(f"Asset not found locally and cloud storage is not configured: {uri}")

    def load_image(self, uri: str):
        """Loads an image from the specified URI and returns it as a PIL Image."""
        from PIL import Image
        full_path = self._resolve_uri(uri)
        if not full_path.exists():
            raise FileNotFoundError(f"Asset not found: {uri}")
        return Image.open(full_path)

    def get_local_path(self, uri: str) -> str:
        """
        TEMPORARY: Returns the local OS path for providers that haven't been
        fully refactored to accept byte streams yet.
        """
        if not uri:
            return uri
        return str(self._resolve_uri(uri).absolute())

    def create_uri(self, project_id: str, asset_type: str, ext: str = "png") -> str:
        """Helper to generate standard URIs with hierarchical date-based structure."""
        from datetime import datetime
        date_str = datetime.now().strftime("%Y/%m/%d")
        # PRODUCTION: Use full hex to prevent brute-force (especially if direct access is used)
        filename = f"{asset_type}_{uuid.uuid4().hex}.{ext}"

        if project_id:
            return f"asset://project/{project_id}/{asset_type}/{date_str}/{filename}"
        return f"asset://system/{asset_type}/{date_str}/{filename}"

    def get_public_url(self, uri_or_path: str) -> str:
        """
        Converts internal URI or absolute local path to a web-accessible URL.
        """
        if not uri_or_path:
            return ""

        if uri_or_path.startswith("http"):
            return uri_or_path

        # Resolve to absolute path first
        try:
            if uri_or_path.startswith("/data/"):
                path = uri_or_path.replace("\\", "/")
                while "/data/data/" in path:
                    path = path.replace("/data/data/", "/data/", 1)
                return path

            full_path = self._resolve_uri(uri_or_path).absolute()
            storage_root_abs = self.storage_root.absolute()

            # Check if it's within storage_root
            if str(full_path).startswith(str(storage_root_abs)):
                rel_to_storage = full_path.relative_to(storage_root_abs)
                # Ensure we return /data/... regardless of current directory
                return "/data/" + str(rel_to_storage).replace("\\", "/")

            # Not in storage root, check if it's in project root
            project_root = storage_root_abs.parent
            if str(full_path).startswith(str(project_root)):
                rel_to_project = full_path.relative_to(project_root)
                # If it's something like data/assets/..., make it /data/assets/...
                path_str = str(rel_to_project).replace("\\", "/")
                return "/" + path_str if not path_str.startswith("/") else path_str

            return uri_or_path
        except Exception as e:
            logger.warning(f"Could not resolve public URL for: {uri_or_path}. Error: {e}")
            return uri_or_path
