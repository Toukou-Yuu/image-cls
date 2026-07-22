from __future__ import annotations

from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from itertools import pairwise
from uuid import UUID, uuid4


class JobState(StrEnum):
    DISCOVERED = "DISCOVERED"
    STABILIZING = "STABILIZING"
    PREPROCESSING = "PREPROCESSING"
    ANNOTATING = "ANNOTATING"
    EMBEDDING = "EMBEDDING"
    INDEXING = "INDEXING"
    CLASSIFIED = "CLASSIFIED"
    COMPLETED = "COMPLETED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    RETRY_PENDING = "RETRY_PENDING"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


HAPPY_PATH: tuple[JobState, ...] = (
    JobState.DISCOVERED,
    JobState.STABILIZING,
    JobState.PREPROCESSING,
    JobState.ANNOTATING,
    JobState.EMBEDDING,
    JobState.INDEXING,
    JobState.CLASSIFIED,
    JobState.COMPLETED,
)
INGEST_PATH: tuple[JobState, ...] = (
    JobState.DISCOVERED,
    JobState.STABILIZING,
    JobState.PREPROCESSING,
    JobState.COMPLETED,
)

_NEXT_HAPPY = dict(pairwise(HAPPY_PATH))
ALLOWED_TRANSITIONS: dict[JobState, frozenset[JobState]] = {
    state: frozenset(
        {
            _NEXT_HAPPY[state],
            JobState.NEEDS_REVIEW,
            JobState.RETRY_PENDING,
            JobState.FAILED,
            JobState.CANCELLED,
        }
    )
    for state in HAPPY_PATH[:-1]
}
ALLOWED_TRANSITIONS.update(
    {
        JobState.RETRY_PENDING: frozenset(
            {JobState.STABILIZING, JobState.FAILED, JobState.CANCELLED}
        ),
        JobState.NEEDS_REVIEW: frozenset(
            {JobState.RETRY_PENDING, JobState.COMPLETED, JobState.CANCELLED}
        ),
        JobState.FAILED: frozenset({JobState.RETRY_PENDING}),
        JobState.COMPLETED: frozenset(),
        JobState.CANCELLED: frozenset(),
    }
)


def allowed_transitions(task_type: str, state: JobState) -> frozenset[JobState]:
    if task_type == "content_analysis":
        content_transitions: dict[JobState, frozenset[JobState]] = {
            JobState.DISCOVERED: frozenset(
                {
                    JobState.ANNOTATING,
                    JobState.EMBEDDING,
                    JobState.RETRY_PENDING,
                    JobState.CANCELLED,
                }
            ),
            JobState.ANNOTATING: frozenset(
                {JobState.EMBEDDING, JobState.RETRY_PENDING, JobState.FAILED, JobState.CANCELLED}
            ),
            JobState.EMBEDDING: frozenset(
                {JobState.INDEXING, JobState.RETRY_PENDING, JobState.FAILED, JobState.CANCELLED}
            ),
            JobState.INDEXING: frozenset(
                {JobState.COMPLETED, JobState.RETRY_PENDING, JobState.FAILED, JobState.CANCELLED}
            ),
            JobState.RETRY_PENDING: frozenset(
                {JobState.ANNOTATING, JobState.EMBEDDING, JobState.FAILED, JobState.CANCELLED}
            ),
            JobState.FAILED: frozenset({JobState.RETRY_PENDING}),
            JobState.COMPLETED: frozenset(),
            JobState.CANCELLED: frozenset(),
        }
        return content_transitions.get(state, frozenset())
    if task_type not in {"ingest", "artifact_repair"}:
        return ALLOWED_TRANSITIONS.get(state, frozenset())
    next_states = dict(pairwise(INGEST_PATH))
    if state in next_states:
        return frozenset(
            {
                next_states[state],
                JobState.RETRY_PENDING,
                JobState.FAILED,
                JobState.CANCELLED,
            }
        )
    if state is JobState.RETRY_PENDING:
        return frozenset({JobState.STABILIZING, JobState.FAILED, JobState.CANCELLED})
    if state is JobState.FAILED:
        return frozenset({JobState.RETRY_PENDING})
    return frozenset()


class InvalidJobTransition(ValueError):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


def make_idempotency_key(image_id: str, task_type: str, feature_version: str) -> str:
    return f"{image_id}:{task_type}:{feature_version}"


def retry_delay_seconds(attempt_count: int, delays: tuple[int, ...]) -> int:
    if not delays:
        raise ValueError("at least one retry delay is required")
    return delays[min(max(attempt_count - 1, 0), len(delays) - 1)]


@dataclass(frozen=True, slots=True)
class JobSnapshot:
    id: UUID = field(default_factory=uuid4)
    image_id: str | None = None
    task_type: str = "demo_projection"
    feature_version: str = "phase0-v1"
    idempotency_key: str = ""
    state: JobState = JobState.DISCOVERED
    progress: float = 0.0
    attempt_count: int = 0
    max_attempts: int = 3
    error_type: str | None = None
    error_message: str | None = None
    next_attempt_at: datetime | None = None
    updated_at: datetime = field(default_factory=utc_now)

    def transition(
        self,
        target: JobState,
        *,
        progress: float | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        retry_delay: int | None = None,
    ) -> JobSnapshot:
        if target not in allowed_transitions(self.task_type, self.state):
            raise InvalidJobTransition(f"Illegal job transition: {self.state} -> {target}")
        next_progress = self.progress if progress is None else max(0.0, min(progress, 1.0))
        return replace(
            self,
            state=target,
            progress=next_progress,
            error_type=error_type,
            error_message=error_message,
            next_attempt_at=(
                utc_now() + timedelta(seconds=retry_delay)
                if target == JobState.RETRY_PENDING and retry_delay is not None
                else None
            ),
            updated_at=utc_now(),
        )
