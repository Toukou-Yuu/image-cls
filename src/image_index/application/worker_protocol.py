from __future__ import annotations

from dataclasses import dataclass

from image_index.domain.jobs import JobState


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
