"""Compatibility exports for the application-owned worker protocol."""

from image_index.application.worker_protocol import (
    PreprocessFailure,
    PreprocessOptions,
    PreprocessRequest,
    PreprocessResult,
    PreprocessStarted,
    WorkControl,
    WorkFailure,
    WorkProgress,
    WorkRequest,
    WorkResult,
    WorkSubmissionStatus,
)

__all__ = [
    "PreprocessFailure",
    "PreprocessOptions",
    "PreprocessRequest",
    "PreprocessResult",
    "PreprocessStarted",
    "WorkControl",
    "WorkFailure",
    "WorkProgress",
    "WorkRequest",
    "WorkResult",
    "WorkSubmissionStatus",
]
