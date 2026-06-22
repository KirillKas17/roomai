import os
from fastapi import UploadFile
from core.exceptions.base import ValidationException
from core.logging.logger import get_logger

logger = get_logger()

class SecurityValidator:
    """
    Handles security validation for uploads, paths, and payloads.
    """

    ALLOWED_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}
    ALLOWED_MIME_TYPES = {'image/png', 'image/jpeg', 'image/webp'}
    MAX_FILE_SIZE = 50 * 1024 * 1024  # 50MB
    MAX_IMAGE_PIXELS = 4096 * 4096  # 4096x4096 limit

    @staticmethod
    def validate_upload(file_size: int, content_type: str, filename: str | None = None, content: bytes | None = None) -> bool:
        """
        Comprehensive upload validation.
        """
        # 1. Size check
        if file_size > SecurityValidator.MAX_FILE_SIZE:
            logger.warning(f"File upload rejected: Size {file_size} exceeds limit")
            raise ValidationException(f"File too large. Max size is {SecurityValidator.MAX_FILE_SIZE // (1024*1024)}MB", field="file_size")

        # 2. MIME check
        if content_type not in SecurityValidator.ALLOWED_MIME_TYPES:
            logger.warning(f"File upload rejected: Invalid MIME type {content_type}")
            raise ValidationException(f"Invalid file type. Allowed: {', '.join(SecurityValidator.ALLOWED_EXTENSIONS)}", field="content_type")

        # 3. Extension check (if filename provided)
        if filename:
            ext = os.path.splitext(filename)[1].lower()
            if ext not in SecurityValidator.ALLOWED_EXTENSIONS:
                logger.warning(f"File upload rejected: Invalid extension {ext}")
                raise ValidationException("Invalid file extension", field="filename")

        # 4. Decompression bomb check (if content is provided)
        if content:
            import io
            from PIL import Image
            try:
                with Image.open(io.BytesIO(content)) as img:
                    width, height = img.size
                    if width * height > SecurityValidator.MAX_IMAGE_PIXELS:
                        logger.warning(f"Decompression bomb detected: {width}x{height} pixels")
                        raise ValidationException("Image resolution is too high. Maximum resolution is 4096x4096.", field="content")
            except ValidationException:
                raise
            except Exception as e:
                logger.warning(f"Corrupted image upload attempt: {e}")
                raise ValidationException("Invalid or corrupted image file", field="content")

        return True

    @staticmethod
    def sanitize_path(path: str) -> str:
        """
        Basic path sanitization to prevent traversal.
        """
        if not path:
            return path
        normalized = os.path.normpath(path)
        # Check only for directory traversal climb ups
        if ".." in normalized.split(os.sep) or ".." in normalized.split("/"):
            logger.error(f"Potential Path Traversal attempt detected: {path}")
            raise ValidationException("Invalid path", field="path")
        return path

    @staticmethod
    def validate_prompt(prompt: str) -> str:
        """
        Sanitizes user input prompt.
        """
        if not prompt:
            return ""
        # Remove potentially dangerous characters or excessive length
        sanitized = prompt.strip()[:500]
        return sanitized

    @staticmethod
    def validate_url(url: str) -> bool:
        """
        Comprehensive SSRF protection: block all private, local and reserved IP ranges.
        """
        from urllib.parse import urlparse
        import socket
        import ipaddress
        try:
            parsed = urlparse(url)
            if parsed.scheme not in ('http', 'https'):
                return False

            host = parsed.hostname
            if not host:
                return False

            # Resolve to IP to check for local/private ranges
            # We resolve both IPv4 and IPv6 if possible
            try:
                addr_info = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == 'https' else 80))
                for family, kind, proto, canonname, sockaddr in addr_info:
                    ip_str = sockaddr[0]
                    ip = ipaddress.ip_address(ip_str)

                    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved:
                        logger.warning(f"SSRF Protection: Blocked access to private/reserved IP {ip_str} for host {host}")
                        return False

                    # Special check for cloud metadata service (IPv4)
                    if ip_str == "169.254.169.254":
                        return False
            except Exception as e:
                logger.error(f"SSRF Protection: Failed to resolve host {host}: {e}")
                return False

            return True
        except Exception:
            return False
