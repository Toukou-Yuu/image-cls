from __future__ import annotations

from uuid import uuid4

from image_index.application.ports import JobRepository, WorkerGateway
from image_index.application.worker_protocol import (
    WorkFailure,
    WorkProgress,
    WorkRequest,
    WorkResult,
)
from image_index.domain.jobs import (
    JobSnapshot,
    JobState,
    make_idempotency_key,
    retry_delay_seconds,
    utc_now,
)


class JobService:
    def __init__(
        self,
        repository: JobRepository,
        worker: WorkerGateway,
        *,
        max_attempts: int,
        retry_delays: tuple[int, ...],
    ) -> None:
        self.repository = repository
        self.worker = worker
        self.max_attempts = max_attempts
        self.retry_delays = retry_delays

    def start_demo(self, scenario: str = "success") -> JobSnapshot:
        image_id = f"demo-{uuid4()}"
        job = JobSnapshot(
            image_id=image_id,
            idempotency_key=make_idempotency_key(image_id, "demo_projection", "phase0-v1"),
            max_attempts=self.max_attempts,
        )
        stored = self.repository.create_or_get(job)
        if stored.state == JobState.DISCOVERED:
            stored = self.repository.transition(str(stored.id), JobState.STABILIZING, progress=0.02)
        elif stored.state in {JobState.RETRY_PENDING, JobState.FAILED}:
            if stored.state == JobState.FAILED:
                stored = self.repository.transition(str(stored.id), JobState.RETRY_PENDING)
            stored = self.repository.transition(str(stored.id), JobState.STABILIZING, progress=0.02)
        self.worker.submit(WorkRequest(job_id=str(stored.id), scenario=scenario))
        return stored

    def cancel(self, job_id: str) -> None:
        self.worker.cancel(job_id)

    def retry(self, job_id: str) -> JobSnapshot:
        current = self.repository.get(job_id)
        if current is None:
            raise KeyError(job_id)
        if current.next_attempt_at is not None and current.next_attempt_at > utc_now():
            raise ValueError("retry backoff has not elapsed")
        if current.state == JobState.FAILED:
            self.repository.transition(job_id, JobState.RETRY_PENDING)
        restarted = self.repository.transition(job_id, JobState.STABILIZING, progress=0.02)
        self.worker.submit(WorkRequest(job_id=job_id, scenario="success"))
        return restarted

    def handle_worker_event(self, event: object) -> JobSnapshot | None:
        if isinstance(event, WorkProgress):
            current = self.repository.get(event.job_id)
            if current is None or current.state == event.state:
                return current
            return self.repository.transition(event.job_id, event.state, progress=event.progress)
        if isinstance(event, WorkFailure):
            target = JobState.RETRY_PENDING if event.retryable else JobState.FAILED
            current = self.repository.get(event.job_id)
            if current is None:
                return None
            delay = (
                retry_delay_seconds(current.attempt_count, self.retry_delays)
                if event.retryable
                else None
            )
            return self.repository.transition(
                event.job_id,
                target,
                error_type=event.error_type,
                error_message=event.message,
                retry_delay=delay,
            )
        if isinstance(event, WorkResult):
            return self.repository.get(event.job_id)
        return None

    def recover(self) -> list[JobSnapshot]:
        return self.repository.recover_incomplete()
