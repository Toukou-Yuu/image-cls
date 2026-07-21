from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from image_index.domain.ingestion import FileObservation, ImageProbeResult
from image_index.domain.jobs import JobState


class WorkSubmissionStatus(StrEnum):
    ACCEPTED = "accepted"
    BACKPRESSURE = "backpressure"


@dataclass(frozen=True, slots=True)
class WorkRequest:
    job_id: str
    scenario: str = "success"


@dataclass(frozen=True, slots=True)
class WorkControl:
    job_id: str
    action: str


@dataclass(frozen=True, slots=True)
class WorkProgress:
    job_id: str
    state: JobState
    progress: float


@dataclass(frozen=True, slots=True)
class WorkResult:
    job_id: str


@dataclass(frozen=True, slots=True)
class WorkFailure:
    job_id: str
    error_type: str
    message: str
    retryable: bool


@dataclass(frozen=True, slots=True)
class PreprocessOptions:
    cache_dir: Path
    cache_version: str
    thumbnail_edges: tuple[int, ...]
    max_edge: int
    jpeg_quality: int
    max_pixels: int
    allocation_limit_mb: int
    animated_frame_limit: int
    long_image_slice_ratio: float
    long_image_max_slices: int
    long_image_slice_overlap: float
    quick_hash_sample_bytes: int
    timeout_seconds: int


@dataclass(frozen=True, slots=True)
class PreprocessRequest:
    job_id: str
    observation: FileObservation
    options: PreprocessOptions


@dataclass(frozen=True, slots=True)
class PreprocessStarted:
    job_id: str


@dataclass(frozen=True, slots=True)
class PreprocessResult:
    job_id: str
    observation: FileObservation
    result: ImageProbeResult


@dataclass(frozen=True, slots=True)
class PreprocessFailure:
    job_id: str
    error_type: str
    message: str
    retryable: bool
