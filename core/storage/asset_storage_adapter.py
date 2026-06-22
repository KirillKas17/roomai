import os
import hashlib
from pathlib import Path
from typing import Protocol, BinaryIO, Union, List, Tuple
import shutil
import asyncio
from core.logging.logger import get_logger

logger = get_logger()

class AssetStorageAdapter(Protocol):
    async def save_asset(self, key: str, content: Union[BinaryIO, bytes]) -> str:
        """Saves content (bytes or binary stream) to the given key and returns it."""
        ...

    async def load_asset(self, key: str) -> BinaryIO:
        """Loads and returns the content of the asset as a binary stream."""
        ...

    async def delete_asset(self, key: str) -> None:
        """Deletes the asset at the specified key."""
        ...

    async def asset_exists(self, key: str) -> bool:
        """Checks if the asset exists at the specified key."""
        ...

    async def generate_presigned_url(self, key: str, mode: str = "read", expiry: int = 3600) -> str:
        """Generates a presigned URL for downloading or uploading the asset."""
        ...

    async def verify_checksum(self, key: str, expected_checksum: str) -> bool:
        """Verifies if the asset matches the expected SHA256 checksum."""
        ...

    async def start_multipart_upload(self, key: str) -> str:
        """Starts a multipart upload session and returns an upload ID."""
        ...

    async def upload_part(self, key: str, upload_id: str, part_number: int, content: bytes) -> str:
        """Uploads a single part of a multipart asset and returns its ETag/hash."""
        ...

    async def complete_multipart_upload(self, key: str, upload_id: str, parts: List[Tuple[int, str]]) -> str:
        """Completes the multipart upload session."""
        ...


class LocalFilesystemAssetStorage(AssetStorageAdapter):
    def __init__(self, storage_root: Union[str, Path]):
        self.storage_root = Path(storage_root).absolute()
        self.storage_root.mkdir(parents=True, exist_ok=True)
        self._multipart_sessions: dict[str, dict[int, bytes]] = {}

    def _resolve_path(self, key: str) -> Path:
        if key.startswith("asset://"):
            parts = key.replace("asset://", "").split("/")
            if parts[0] == "project" and len(parts) >= 3:
                project_id = parts[1]
                relative_path = "/".join(parts[2:])
                return self.storage_root / "projects" / project_id / relative_path
            elif parts[0] == "system":
                relative_path = "/".join(parts[1:])
                return self.storage_root / "system" / relative_path
            return self.storage_root / "/".join(parts)

        if key.startswith("/data/"):
            relative_path = key[6:].lstrip("/").replace("\\", "/")
            return self.storage_root / relative_path

        if os.path.isabs(key):
            return Path(key)

        return self.storage_root / key.replace("\\", "/").lstrip("./")

    async def save_asset(self, key: str, content: Union[BinaryIO, bytes]) -> str:
        full_path = self._resolve_path(key)

        def write_sync():
            full_path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                with open(full_path, "wb") as f:
                    f.write(content)
            else:
                with open(full_path, "wb") as f:
                    shutil.copyfileobj(content, f)

        await asyncio.to_thread(write_sync)
        logger.info(f"Saved local asset to {full_path}")
        return key

    async def load_asset(self, key: str) -> BinaryIO:
        full_path = self._resolve_path(key)
        if not full_path.exists():
            raise FileNotFoundError(f"Local asset not found: {key} (path: {full_path})")
        return open(full_path, "rb")

    async def delete_asset(self, key: str) -> None:
        full_path = self._resolve_path(key)
        if full_path.exists():
            if full_path.is_file():
                full_path.unlink()
            elif full_path.is_dir():
                shutil.rmtree(full_path)
            logger.info(f"Deleted local asset: {full_path}")

    async def asset_exists(self, key: str) -> bool:
        full_path = self._resolve_path(key)
        return full_path.exists()

    async def generate_presigned_url(self, key: str, mode: str = "read", expiry: int = 3600) -> str:
        # For local filesystem, we return a standard file or localhost URL representation
        full_path = self._resolve_path(key)
        return f"file:///{full_path.as_posix()}?expires={expiry}&mode={mode}"

    async def verify_checksum(self, key: str, expected_checksum: str) -> bool:
        full_path = self._resolve_path(key)

        def verify_sync():
            if not full_path.exists():
                return False
            sha = hashlib.sha256()
            with open(full_path, "rb") as f:
                while chunk := f.read(8192):
                    sha.update(chunk)
            return sha.hexdigest() == expected_checksum

        return await asyncio.to_thread(verify_sync)

    async def start_multipart_upload(self, key: str) -> str:
        upload_id = hashlib.md5(key.encode()).hexdigest()
        self._multipart_sessions[upload_id] = {}
        logger.info(f"[Local Storage] Started multipart upload {upload_id} for key {key}")
        return upload_id

    async def upload_part(self, key: str, upload_id: str, part_number: int, content: bytes) -> str:
        if upload_id not in self._multipart_sessions:
            raise KeyError(f"Upload session {upload_id} not found.")
        self._multipart_sessions[upload_id][part_number] = content
        part_hash = hashlib.sha256(content).hexdigest()
        logger.info(f"[Local Storage] Uploaded part {part_number} for session {upload_id}")
        return part_hash

    async def complete_multipart_upload(self, key: str, upload_id: str, parts: List[Tuple[int, str]]) -> str:
        if upload_id not in self._multipart_sessions:
            raise KeyError(f"Upload session {upload_id} not found.")

        full_path = self._resolve_path(key)
        full_path.parent.mkdir(parents=True, exist_ok=True)

        # Sort and write all parts
        sorted_parts = sorted(parts, key=lambda p: p[0])
        with open(full_path, "wb") as f:
            for part_num, _ in sorted_parts:
                part_data = self._multipart_sessions[upload_id].get(part_num, b"")
                f.write(part_data)

        del self._multipart_sessions[upload_id]
        logger.info(f"[Local Storage] Completed multipart upload {upload_id} for key {key}")
        return key


class S3AssetStorage(AssetStorageAdapter):
    """S3 Asset Storage with support for real AWS S3 and local telemetry/mock fallback."""
    def __init__(
        self,
        bucket_name: str,
        region_name: str = "us-east-1",
        aws_access_key_id: Union[str, None] = None,
        aws_secret_access_key: Union[str, None] = None,
        endpoint_url: Union[str, None] = None
    ):
        self.bucket_name = bucket_name
        self.region_name = region_name
        self._mock_data: dict[str, bytes] = {}
        self._multipart_sessions: dict[str, dict[int, bytes]] = {}
        self.use_real_s3 = False

        try:
            import boto3
            from botocore.config import Config

            from core.config.manager import ConfigManager
            config = ConfigManager.get_instance()
            key_id = aws_access_key_id or config.get("aws.access_key_id") or config.get("s3.access_key_id")
            secret_key = aws_secret_access_key or config.get("aws.secret_access_key") or config.get("s3.secret_access_key")
            ep_url = endpoint_url or config.get("s3.endpoint_url")
            reg_name = region_name or config.get("s3.region_name") or "us-east-1"

            kwargs = {}
            if key_id:
                kwargs["aws_access_key_id"] = key_id
            if secret_key:
                kwargs["aws_secret_access_key"] = secret_key
            if ep_url:
                kwargs["endpoint_url"] = ep_url
            if reg_name:
                kwargs["region_name"] = reg_name

            # Configure connection timeouts
            s3_config = Config(
                connect_timeout=5,
                read_timeout=10,
                retries={'max_attempts': 2}
            )
            self.s3_client = boto3.client("s3", config=s3_config, **kwargs)
            # Verify bucket accessibility
            self.s3_client.head_bucket(Bucket=bucket_name)
            self.use_real_s3 = True
            logger.info(f"S3AssetStorage initialized in REAL S3 mode for bucket '{bucket_name}'")
        except Exception as e:
            logger.warning(f"S3AssetStorage initialized in MOCK mode: {e}")

    async def save_asset(self, key: str, content: Union[BinaryIO, bytes]) -> str:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        import io
        if isinstance(content, bytes):
            fileobj = io.BytesIO(content)
        else:
            fileobj = content

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.upload_fileobj(
                    fileobj,
                    self.bucket_name,
                    clean_key
                )
            )
            return f"s3://{self.bucket_name}/{clean_key}"
        else:
            logger.info(f"[Mock S3] Saving asset {clean_key} to mock bucket {self.bucket_name}")
            data_bytes = fileobj.read() if not isinstance(content, bytes) else content
            self._mock_data[clean_key] = data_bytes
            return f"s3://{self.bucket_name}/{clean_key}"

    async def load_asset(self, key: str) -> BinaryIO:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            import io
            loop = asyncio.get_running_loop()
            out = io.BytesIO()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.download_fileobj(
                    self.bucket_name,
                    clean_key,
                    out
                )
            )
            out.seek(0)
            return out
        else:
            logger.info(f"[Mock S3] Loading asset {clean_key} from mock bucket {self.bucket_name}")
            if clean_key not in self._mock_data:
                raise FileNotFoundError(f"S3 asset not found: {clean_key}")
            import io
            return io.BytesIO(self._mock_data[clean_key])

    async def delete_asset(self, key: str) -> None:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.delete_object(
                    Bucket=self.bucket_name,
                    Key=clean_key
                )
            )
        else:
            logger.info(f"[Mock S3] Deleting asset {clean_key} from mock bucket {self.bucket_name}")
            self._mock_data.pop(clean_key, None)

    async def asset_exists(self, key: str) -> bool:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            try:
                await loop.run_in_executor(
                    None,
                    lambda: self.s3_client.head_object(
                        Bucket=self.bucket_name,
                        Key=clean_key
                    )
                )
                return True
            except Exception:
                return False
        else:
            return clean_key in self._mock_data

    async def generate_presigned_url(self, key: str, mode: str = "read", expiry: int = 3600) -> str:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            method = "get_object" if mode == "read" else "put_object"
            url = await loop.run_in_executor(
                None,
                lambda: self.s3_client.generate_presigned_url(
                    ClientMethod=method,
                    Params={'Bucket': self.bucket_name, 'Key': clean_key},
                    ExpiresIn=expiry
                )
            )
            return url
        else:
            return f"https://s3.{self.region_name}.amazonaws.com/{self.bucket_name}/{clean_key}?AWSAccessKeyId=MOCK&Signature=MOCK&Expires={expiry}"

    async def verify_checksum(self, key: str, expected_checksum: str) -> bool:
        try:
            stream = await self.load_asset(key)
            data = stream.read()
            stream.close()
            h = hashlib.sha256(data).hexdigest()
            return h == expected_checksum
        except Exception:
            return False

    async def start_multipart_upload(self, key: str) -> str:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            res = await loop.run_in_executor(
                None,
                lambda: self.s3_client.create_multipart_upload(
                    Bucket=self.bucket_name,
                    Key=clean_key
                )
            )
            return res["UploadId"]
        else:
            upload_id = f"s3-upload-{hashlib.md5(clean_key.encode()).hexdigest()}"
            self._multipart_sessions[upload_id] = {}
            return upload_id

    async def upload_part(self, key: str, upload_id: str, part_number: int, content: bytes) -> str:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            res = await loop.run_in_executor(
                None,
                lambda: self.s3_client.upload_part(
                    Bucket=self.bucket_name,
                    Key=clean_key,
                    UploadId=upload_id,
                    PartNumber=part_number,
                    Body=content
                )
            )
            return res["ETag"]
        else:
            if upload_id not in self._multipart_sessions:
                raise KeyError(f"Upload session {upload_id} not found.")
            self._multipart_sessions[upload_id][part_number] = content
            return hashlib.md5(content).hexdigest()

    async def complete_multipart_upload(self, key: str, upload_id: str, parts: List[Tuple[int, str]]) -> str:
        clean_key = key.replace("\\", "/").lstrip("/")
        if clean_key.startswith("asset://"):
            clean_key = clean_key.replace("asset://", "", 1)
        if clean_key.startswith("data/"):
            clean_key = clean_key.replace("data/", "", 1)

        if self.use_real_s3:
            loop = asyncio.get_running_loop()
            formatted_parts = [{'PartNumber': p[0], 'ETag': p[1]} for p in parts]
            await loop.run_in_executor(
                None,
                lambda: self.s3_client.complete_multipart_upload(
                    Bucket=self.bucket_name,
                    Key=clean_key,
                    UploadId=upload_id,
                    MultipartUpload={'Parts': formatted_parts}
                )
            )
            return f"s3://{self.bucket_name}/{clean_key}"
        else:
            if upload_id not in self._multipart_sessions:
                raise KeyError(f"Upload session {upload_id} not found.")
            sorted_parts = sorted(parts, key=lambda p: p[0])
            buffer = bytearray()
            for p_num, _ in sorted_parts:
                buffer.extend(self._multipart_sessions[upload_id].get(p_num, b""))
            self._mock_data[clean_key] = bytes(buffer)
            del self._multipart_sessions[upload_id]
            return f"s3://{self.bucket_name}/{clean_key}"


class CloudflareR2Storage(S3AssetStorage):
    """Cloudflare R2 Storage based on S3-compatible protocol integration."""
    def __init__(
        self,
        account_id: str,
        bucket_name: str,
        aws_access_key_id: Union[str, None] = None,
        aws_secret_access_key: Union[str, None] = None
    ):
        from core.config.manager import ConfigManager
        config = ConfigManager.get_instance()
        endpoint_url = None
        r2_acc = account_id or config.get("r2.account_id")
        if r2_acc:
            endpoint_url = f"https://{r2_acc}.r2.cloudflarestorage.com"

        super().__init__(
            bucket_name=bucket_name,
            region_name="auto",
            aws_access_key_id=aws_access_key_id or config.get("r2.access_key_id"),
            aws_secret_access_key=aws_secret_access_key or config.get("r2.secret_access_key"),
            endpoint_url=endpoint_url
        )
