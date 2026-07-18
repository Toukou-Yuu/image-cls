from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from image_index.domain.jobs import HAPPY_PATH, JobSnapshot, JobState, utc_now
from image_index.infrastructure.database.models import JobRow


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _snapshot(row: JobRow) -> JobSnapshot:
    return JobSnapshot(
        id=UUID(row.id),
        image_id=row.image_id,
        task_type=row.task_type,
        feature_version=row.feature_version,
        idempotency_key=row.idempotency_key,
        state=JobState(row.state),
        progress=row.progress,
        attempt_count=row.attempt_count,
        max_attempts=row.max_attempts,
        error_type=row.error_type,
        error_message=row.error_message,
        next_attempt_at=_aware(row.next_attempt_at),
        updated_at=_aware(row.updated_at) or utc_now(),
    )


class SqlAlchemyJobRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def create_or_get(self, job: JobSnapshot) -> JobSnapshot:
        with self._session_factory.begin() as session:
            existing = session.scalar(
                select(JobRow).where(JobRow.idempotency_key == job.idempotency_key)
            )
            if existing is not None:
                return _snapshot(existing)
            row = JobRow(
                id=str(job.id),
                image_id=job.image_id,
                task_type=job.task_type,
                feature_version=job.feature_version,
                idempotency_key=job.idempotency_key,
                state=job.state.value,
                progress=job.progress,
                attempt_count=job.attempt_count,
                max_attempts=job.max_attempts,
                error_type=job.error_type,
                error_message=job.error_message,
                updated_at=job.updated_at,
            )
            session.add(row)
            try:
                session.flush()
            except IntegrityError:
                session.rollback()
                with self._session_factory() as retry_session:
                    found = retry_session.scalar(
                        select(JobRow).where(JobRow.idempotency_key == job.idempotency_key)
                    )
                    if found is None:
                        raise
                    return _snapshot(found)
            return _snapshot(row)

    def get(self, job_id: str) -> JobSnapshot | None:
        with self._session_factory() as session:
            row = session.get(JobRow, job_id)
            return None if row is None else _snapshot(row)

    def list_recent(self, limit: int = 20) -> list[JobSnapshot]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(JobRow).order_by(JobRow.updated_at.desc()).limit(limit)
            ).all()
            return [_snapshot(row) for row in rows]

    def transition(
        self,
        job_id: str,
        target: JobState,
        *,
        progress: float | None = None,
        error_type: str | None = None,
        error_message: str | None = None,
        retry_delay: int | None = None,
    ) -> JobSnapshot:
        with self._session_factory.begin() as session:
            row = session.get(JobRow, job_id)
            if row is None:
                raise KeyError(job_id)
            current = _snapshot(row)
            updated = current.transition(
                target,
                progress=progress,
                error_type=error_type,
                error_message=error_message,
                retry_delay=retry_delay,
            )
            row.state = updated.state.value
            row.progress = updated.progress
            row.error_type = updated.error_type
            row.error_message = updated.error_message
            row.next_attempt_at = updated.next_attempt_at
            row.updated_at = updated.updated_at
            if target == JobState.STABILIZING:
                row.attempt_count += 1
            session.flush()
            return _snapshot(row)

    def recover_incomplete(self) -> list[JobSnapshot]:
        active_states = [state.value for state in HAPPY_PATH[:-1]]
        recovered: list[JobSnapshot] = []
        with self._session_factory.begin() as session:
            rows = session.scalars(select(JobRow).where(JobRow.state.in_(active_states))).all()
            for row in rows:
                row.state = (
                    JobState.RETRY_PENDING.value
                    if row.attempt_count < row.max_attempts
                    else JobState.FAILED.value
                )
                row.error_type = "APP_RESTART"
                row.error_message = "任务因应用退出而中断"
                row.next_attempt_at = utc_now()
                row.updated_at = utc_now()
                recovered.append(_snapshot(row))
        return recovered
