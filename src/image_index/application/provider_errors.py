from __future__ import annotations

from enum import StrEnum


class ProviderErrorType(StrEnum):
    RATE_LIMIT = "RATE_LIMIT"
    TIMEOUT = "TIMEOUT"
    UNREACHABLE = "UNREACHABLE"
    SERVER_ERROR = "SERVER_ERROR"
    AUTH_OR_CONFIG = "AUTH_OR_CONFIG"
    INVALID_JSON = "INVALID_JSON"
    CONTENT_REFUSAL = "CONTENT_REFUSAL"
    CAPABILITY_ERROR = "CAPABILITY_ERROR"
    MODEL_MISMATCH = "MODEL_MISMATCH"
    INVALID_VECTOR = "INVALID_VECTOR"
    CIRCUIT_OPEN = "CIRCUIT_OPEN"


class ProviderError(RuntimeError):
    def __init__(self, error_type: ProviderErrorType, message: str, *, retryable: bool) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.retryable = retryable
