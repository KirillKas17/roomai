from typing import Any


class RoomAIException(Exception):
    """Base exception for RoomAI domain."""
    def __init__(self, message: str, code: str = "internal_error", details: dict[str, Any] | None = None):
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(self.message)

class ProviderException(RoomAIException):
    """Exception raised by external providers (AI, Vision, etc.)."""
    def __init__(self, provider: str, message: str, is_retryable: bool = False):
        super().__init__(message, code=f"provider_error_{provider}")
        self.provider = provider
        self.is_retryable = is_retryable

class ValidationException(RoomAIException):
    """Exception raised for invalid input (API, DTO)."""
    def __init__(self, message: str, field: str | None = None):
        super().__init__(message, code="validation_error", details={"field": field} if field else None)

class StorageException(RoomAIException):
    """Exception raised for storage/file operations."""
    def __init__(self, message: str):
        super().__init__(message, code="storage_error")

class GenerationProviderUnavailable(RoomAIException):
    """Exception raised when no cloud generation provider is available and local is disabled."""
    def __init__(self, message: str, details: dict[str, Any] | None = None):
        super().__init__(message, code="generation_provider_unavailable", details=details)

class InsufficientVRAMError(RoomAIException):
    """Exception raised when target GPU does not have enough free VRAM for loading local models."""
    def __init__(self, message: str, required_mb: float, free_mb: float):
        super().__init__(
            f"{message} (Required: {required_mb:.1f}MB, Free: {free_mb:.1f}MB)",
            code="insufficient_vram",
            details={"required_mb": required_mb, "free_mb": free_mb}
        )


class PipelineEnforcementError(RoomAIException):
    """Exception raised when a mandatory runtime P0 invariant is bypassed."""
    def __init__(self, message: str):
        super().__init__(message, code="enforcement_error")


class GeometryValidationException(RoomAIException):
    """Exception raised when geometry preservation inputs are missing in a production request."""
    def __init__(self, message: str):
        super().__init__(message, code="geometry_validation_error")

