import os
from typing import BinaryIO
from io import BytesIO

from providers.storage.base import BaseStorageProvider
from providers.storage.local_provider import LocalStorageProvider
from core.logging.logger import get_logger

logger = get_logger()

try:
    import boto3
    from botocore.exceptions import ClientError
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False


class S3StorageProvider(BaseStorageProvider):
    def __init__(
        self,
        bucket_name: str | None = None,
        aws_access_key_id: str | None = None,
        aws_secret_access_key: str | None = None,
        endpoint_url: str | None = None,
        region_name: str | None = None,
        local_fallback_dir: str = "data"
    ):
        self.bucket_name = bucket_name
        self.local_fallback = LocalStorageProvider(base_dir=local_fallback_dir)
        self.use_s3 = BOTO3_AVAILABLE and bool(bucket_name)

        if self.use_s3:
            try:
                kwargs = {}
                if aws_access_key_id:
                    kwargs["aws_access_key_id"] = aws_access_key_id
                if aws_secret_access_key:
                    kwargs["aws_secret_access_key"] = aws_secret_access_key
                if endpoint_url:
                    kwargs["endpoint_url"] = endpoint_url
                if region_name:
                    kwargs["region_name"] = region_name

                self.s3_client = boto3.client("s3", **kwargs)
                # Verify bucket exists/accessible
                self.s3_client.head_bucket(Bucket=bucket_name)
                logger.info(f"S3StorageProvider initialized successfully for bucket '{bucket_name}'")
            except Exception as e:
                logger.warning(f"Failed to connect to S3 bucket '{bucket_name}': {e}. Falling back to local storage.")
                self.use_s3 = False
        else:
            if not BOTO3_AVAILABLE:
                logger.info("boto3 package not installed. S3StorageProvider running in local fallback mode.")
            else:
                logger.info("S3 bucket not configured. S3StorageProvider running in local fallback mode.")

    async def save_file(self, path: str, content: BinaryIO) -> str:
        if not self.use_s3:
            return await self.local_fallback.save_file(path, content)

        clean_path = path.replace("\\", "/").lstrip("/")
        try:
            # boto3 upload expects bytes or file-like object
            self.s3_client.upload_fileobj(content, self.bucket_name, clean_path)
            logger.info(f"Saved file to S3: {clean_path}")
            return clean_path
        except ClientError as e:
            logger.error(f"Failed to save file to S3 '{clean_path}': {e}")
            # Failsafe local backup
            content.seek(0) if hasattr(content, "seek") else None
            return await self.local_fallback.save_file(path, content)

    async def get_file(self, path: str) -> BinaryIO:
        if not self.use_s3:
            return await self.local_fallback.get_file(path)

        clean_path = path.replace("\\", "/").lstrip("/")
        try:
            out = BytesIO()
            self.s3_client.download_fileobj(self.bucket_name, clean_path, out)
            out.seek(0)
            return out
        except ClientError as e:
            logger.error(f"Failed to fetch file from S3 '{clean_path}': {e}")
            # Try fallback local
            return await self.local_fallback.get_file(path)

    async def delete_file(self, path: str) -> bool:
        if not self.use_s3:
            return await self.local_fallback.delete_file(path)

        clean_path = path.replace("\\", "/").lstrip("/")
        try:
            self.s3_client.delete_object(Bucket=self.bucket_name, Key=clean_path)
            logger.info(f"Deleted file from S3: {clean_path}")
            # Also clean local copy if exists
            await self.local_fallback.delete_file(path)
            return True
        except ClientError as e:
            logger.error(f"Failed to delete file from S3 '{clean_path}': {e}")
            return await self.local_fallback.delete_file(path)

    async def list_files(self, prefix: str) -> list[str]:
        if not self.use_s3:
            return await self.local_fallback.list_files(prefix)

        clean_prefix = prefix.replace("\\", "/").lstrip("/")
        try:
            response = self.s3_client.list_objects_v2(Bucket=self.bucket_name, Prefix=clean_prefix)
            files = []
            if "Contents" in response:
                for obj in response["Contents"]:
                    files.append(obj["Key"])
            return files
        except ClientError as e:
            logger.error(f"Failed to list files from S3 with prefix '{clean_prefix}': {e}")
            return await self.local_fallback.list_files(prefix)
