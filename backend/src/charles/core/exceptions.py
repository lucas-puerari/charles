"""Application exceptions with a stable machine-readable ``code`` (lcs-template contract)."""

from typing import Any


class BaseError(Exception):
    """Base exception: ``message``, stable ``code`` and optional ``details``."""

    def __init__(self, message: str, code: str = "INTERNAL_ERROR", details: dict[str, Any] | None = None) -> None:
        """Store message, code and details."""
        self.message = message
        self.code = code
        self.details = details or {}
        super().__init__(message)


class DomainValidationError(BaseError):
    """Malformed domain input."""

    def __init__(self, message: str, details: dict[str, Any] | None = None) -> None:
        """Use code ``DOMAIN_VALIDATION_ERROR``."""
        super().__init__(message, "DOMAIN_VALIDATION_ERROR", details)


class NotFoundError(BaseError):
    """Resource missing."""

    def __init__(self, message: str = "Resource not found", details: dict[str, Any] | None = None) -> None:
        """Use code ``NOT_FOUND``."""
        super().__init__(message, "NOT_FOUND", details)


class InvalidOperationError(BaseError):
    """Operation not allowed in the current state."""

    def __init__(self, message: str) -> None:
        """Use code ``INVALID_OPERATION``."""
        super().__init__(message, "INVALID_OPERATION")
