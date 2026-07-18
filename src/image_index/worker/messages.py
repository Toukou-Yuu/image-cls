"""Compatibility exports for the application-owned worker protocol."""

from image_index.application.worker_protocol import (
    WorkControl,
    WorkFailure,
    WorkProgress,
    WorkRequest,
    WorkResult,
)

__all__ = ["WorkControl", "WorkFailure", "WorkProgress", "WorkRequest", "WorkResult"]
