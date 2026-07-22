from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import UUID, uuid4

from sqlalchemy import case, delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from image_index.application.dto import AnalysisSource, StoredFeature, VectorRecord
from image_index.domain.ingestion import (
    ArtifactDescriptor,
    CatalogItem,
    CatalogSummary,
    FileObservation,
    ImageProbeResult,
)
from image_index.domain.jobs import HAPPY_PATH, JobSnapshot, JobState, utc_now
from image_index.infrastructure.database.models import (
    FeatureRow,
    ImageArtifactRow,
    ImageLocationRow,
    ImageRow,
    JobRow,
    ModelRunRow,
)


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

    def create_or_get_many(self, jobs: list[JobSnapshot]) -> list[JobSnapshot]:
        if not jobs:
            return []
        ordered = list(dict.fromkeys(job.idempotency_key for job in jobs))
        by_key = {job.idempotency_key: job for job in jobs}
        with self._session_factory.begin() as session:
            rows = session.scalars(select(JobRow).where(JobRow.idempotency_key.in_(ordered))).all()
            stored = {row.idempotency_key: row for row in rows}
            for key in ordered:
                if key in stored:
                    continue
                job = by_key[key]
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
                stored[key] = row
            session.flush()
            return [_snapshot(stored[job.idempotency_key]) for job in jobs]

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
            if target in {JobState.PREPROCESSING, JobState.ANNOTATING, JobState.EMBEDDING}:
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
                    if row.task_type == "content_analysis" or row.attempt_count < row.max_attempts
                    else JobState.FAILED.value
                )
                row.error_type = "APP_RESTART"
                row.error_message = "任务因应用退出而中断"
                row.next_attempt_at = utc_now()
                row.updated_at = utc_now()
                recovered.append(_snapshot(row))
        return recovered

    def prepare_content_jobs(self, feature_version: str) -> int:
        terminal = [
            state.value for state in (JobState.COMPLETED, JobState.FAILED, JobState.CANCELLED)
        ]
        with self._session_factory.begin() as session:
            result = session.execute(
                update(JobRow)
                .where(
                    JobRow.task_type == "content_analysis",
                    JobRow.feature_version != feature_version,
                    JobRow.state.not_in(terminal),
                )
                .values(
                    state=JobState.CANCELLED.value,
                    error_type="FEATURE_SPACE_SUPERSEDED",
                    error_message="任务所属特征空间已被替换",
                    next_attempt_at=None,
                    updated_at=utc_now(),
                )
            )
            return int(cast(Any, result).rowcount or 0)

    def count_by_state(self, task_types: tuple[str, ...]) -> dict[JobState, int]:
        with self._session_factory() as session:
            rows = session.execute(
                select(JobRow.state, func.count(JobRow.id))
                .where(JobRow.task_type.in_(task_types))
                .group_by(JobRow.state)
            ).all()
            return {JobState(state): int(count) for state, count in rows}


class SqlAlchemyCatalogRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    def unchanged(self, observation: FileObservation) -> bool:
        with self._session_factory() as session:
            row = session.scalar(
                select(ImageLocationRow).where(
                    ImageLocationRow.absolute_path == str(observation.absolute_path)
                )
            )
            return bool(
                row is not None
                and row.is_online
                and row.byte_size == observation.byte_size
                and row.modified_ns == observation.modified_ns
            )

    def restore_unchanged(self, observation: FileObservation) -> bool:
        """Restore an offline location or apply a same-volume move without decoding again."""
        with self._session_factory.begin() as session:
            row = session.scalar(
                select(ImageLocationRow).where(
                    ImageLocationRow.root_id == observation.root_id,
                    ImageLocationRow.file_identity == observation.file_identity,
                    ImageLocationRow.byte_size == observation.byte_size,
                    ImageLocationRow.modified_ns == observation.modified_ns,
                )
            )
            if row is None:
                row = session.scalar(
                    select(ImageLocationRow).where(
                        ImageLocationRow.absolute_path == str(observation.absolute_path),
                        ImageLocationRow.byte_size == observation.byte_size,
                        ImageLocationRow.modified_ns == observation.modified_ns,
                    )
                )
            if row is None:
                return False
            row.root_path = str(observation.root_path)
            row.root_id = observation.root_id
            row.relative_path = observation.relative_path
            row.absolute_path = str(observation.absolute_path)
            row.file_identity = observation.file_identity
            row.is_online = True
            row.offline_since = None
            row.last_seen_at = utc_now()
            return True

    def note_seen(self, observation: FileObservation, scan_started_at: datetime) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(ImageLocationRow)
                .where(ImageLocationRow.absolute_path == str(observation.absolute_path))
                .values(last_seen_at=scan_started_at)
            )

    def mark_not_seen(self, root_id: str, scan_started_at: datetime) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(ImageLocationRow)
                .where(
                    ImageLocationRow.root_id == root_id,
                    ImageLocationRow.is_online.is_(True),
                    ImageLocationRow.last_seen_at < scan_started_at,
                )
                .values(is_online=False, offline_since=utc_now())
            )

    def artifacts_for(
        self, observation: FileObservation, cache_version: str
    ) -> tuple[ArtifactDescriptor, ...]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(ImageArtifactRow)
                .join(ImageLocationRow, ImageLocationRow.image_id == ImageArtifactRow.image_id)
                .where(
                    ImageLocationRow.absolute_path == str(observation.absolute_path),
                    ImageArtifactRow.cache_version == cache_version,
                )
            ).all()
            return tuple(
                ArtifactDescriptor(
                    kind=row.kind,
                    variant=row.variant,
                    cache_version=row.cache_version,
                    relative_path=row.relative_path,
                    width=row.width,
                    height=row.height,
                    byte_size=row.byte_size,
                    content_hash=row.content_hash,
                )
                for row in rows
            )

    def upsert_ingested(
        self,
        observation: FileObservation,
        result: ImageProbeResult,
    ) -> str:
        now = utc_now()
        with self._session_factory.begin() as session:
            image = session.scalar(
                select(ImageRow).where(ImageRow.fingerprint == result.content_hash)
            )
            if image is None:
                image = ImageRow(
                    id=str(uuid4()),
                    fingerprint=result.content_hash,
                    quick_fingerprint=result.quick_fingerprint,
                    content_hash=result.content_hash,
                    preprocess_version=(
                        result.artifacts[0].cache_version if result.artifacts else None
                    ),
                    media_type=result.media_type,
                    width=result.width,
                    height=result.height,
                    frame_count=result.frame_count,
                    byte_size=observation.byte_size,
                )
                session.add(image)
                session.flush()
            else:
                image.quick_fingerprint = result.quick_fingerprint
                image.content_hash = result.content_hash
                image.media_type = result.media_type
                image.width = result.width
                image.height = result.height
                image.frame_count = result.frame_count
                image.byte_size = observation.byte_size
                image.updated_at = now

            location = session.scalar(
                select(ImageLocationRow).where(
                    ImageLocationRow.absolute_path == str(observation.absolute_path)
                )
            )
            if location is None:
                location = ImageLocationRow(
                    id=str(uuid4()),
                    image_id=image.id,
                    root_path=str(observation.root_path),
                    root_id=observation.root_id,
                    relative_path=observation.relative_path,
                    absolute_path=str(observation.absolute_path),
                )
                session.add(location)
            location.image_id = image.id
            location.root_path = str(observation.root_path)
            location.root_id = observation.root_id
            location.relative_path = observation.relative_path
            location.byte_size = observation.byte_size
            location.modified_ns = observation.modified_ns
            location.file_identity = observation.file_identity
            location.is_online = True
            location.offline_since = None
            location.last_seen_at = now

            for descriptor in result.artifacts:
                session.execute(
                    delete(ImageArtifactRow).where(
                        ImageArtifactRow.image_id == image.id,
                        ImageArtifactRow.kind == descriptor.kind,
                        ImageArtifactRow.variant == descriptor.variant,
                        ImageArtifactRow.cache_version == descriptor.cache_version,
                    )
                )
                session.add(
                    ImageArtifactRow(
                        id=str(uuid4()),
                        image_id=image.id,
                        kind=descriptor.kind,
                        variant=descriptor.variant,
                        cache_version=descriptor.cache_version,
                        relative_path=descriptor.relative_path,
                        width=descriptor.width,
                        height=descriptor.height,
                        byte_size=descriptor.byte_size,
                        content_hash=descriptor.content_hash,
                    )
                )
            session.flush()
            return image.id

    def mark_offline(self, root_id: str, absolute_path: Path) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(ImageLocationRow)
                .where(
                    ImageLocationRow.root_id == root_id,
                    ImageLocationRow.absolute_path == str(absolute_path),
                )
                .values(is_online=False, offline_since=utc_now())
            )

    def mark_root_offline(self, root_id: str) -> None:
        with self._session_factory.begin() as session:
            session.execute(
                update(ImageLocationRow)
                .where(ImageLocationRow.root_id == root_id)
                .values(is_online=False, offline_since=utc_now())
            )

    def list_catalog(self, limit: int = 256, offset: int = 0) -> list[CatalogItem]:
        with self._session_factory() as session:
            rows = session.execute(
                select(ImageRow, ImageLocationRow, ImageArtifactRow)
                .join(ImageLocationRow, ImageLocationRow.image_id == ImageRow.id)
                .outerjoin(
                    ImageArtifactRow,
                    (ImageArtifactRow.image_id == ImageRow.id)
                    & (ImageArtifactRow.kind == "thumbnail")
                    & (ImageArtifactRow.variant == "256"),
                )
                .where(ImageLocationRow.is_online.is_(True))
                .order_by(
                    ImageLocationRow.last_seen_at.asc(),
                    ImageLocationRow.absolute_path.asc(),
                )
                .offset(offset)
                .limit(limit)
            ).all()
            return [
                CatalogItem(
                    location_id=location.id,
                    image_id=image.id,
                    title=Path(location.absolute_path).name,
                    absolute_path=location.absolute_path,
                    thumbnail_url=(f"image://thumb/{artifact.relative_path}" if artifact else ""),
                    media_type=image.media_type,
                    width=image.width or 0,
                    height=image.height or 0,
                    byte_size=image.byte_size,
                    is_online=location.is_online,
                )
                for image, location, artifact in rows
            ]

    def summary(self) -> CatalogSummary:
        with self._session_factory() as session:
            online_locations = session.scalar(
                select(func.count(ImageLocationRow.id)).where(ImageLocationRow.is_online.is_(True))
            )
            unique_images = session.scalar(
                select(func.count(func.distinct(ImageLocationRow.image_id))).where(
                    ImageLocationRow.is_online.is_(True)
                )
            )
            location_count = int(online_locations or 0)
            image_count = int(unique_images or 0)
            return CatalogSummary(
                online_locations=location_count,
                unique_images=image_count,
                duplicate_locations=max(0, location_count - image_count),
            )

    def analysis_source(self, image_id: str) -> AnalysisSource | None:
        with self._session_factory() as session:
            image = session.get(ImageRow, image_id)
            if image is None:
                return None
            location = session.scalar(
                select(ImageLocationRow)
                .where(
                    ImageLocationRow.image_id == image_id,
                    ImageLocationRow.is_online.is_(True),
                )
                .order_by(ImageLocationRow.last_seen_at.desc())
            )
            if location is None:
                return None
            artifacts = session.scalars(
                select(ImageArtifactRow)
                .where(ImageArtifactRow.image_id == image_id)
                .order_by(ImageArtifactRow.kind.asc(), ImageArtifactRow.variant.asc())
            ).all()
            return AnalysisSource(
                image_id=image_id,
                absolute_path=Path(location.absolute_path),
                media_type=image.media_type,
                width=image.width or 0,
                height=image.height or 0,
                frame_count=image.frame_count or 1,
                artifacts=tuple(
                    ArtifactDescriptor(
                        kind=row.kind,
                        variant=row.variant,
                        cache_version=row.cache_version,
                        relative_path=row.relative_path,
                        width=row.width,
                        height=row.height,
                        byte_size=row.byte_size,
                        content_hash=row.content_hash,
                    )
                    for row in artifacts
                ),
            )

    def list_analysis_sources(self, limit: int = 100000) -> list[AnalysisSource]:
        with self._session_factory() as session:
            rows = session.execute(
                select(ImageRow, ImageLocationRow, ImageArtifactRow)
                .join(ImageLocationRow, ImageLocationRow.image_id == ImageRow.id)
                .outerjoin(ImageArtifactRow, ImageArtifactRow.image_id == ImageRow.id)
                .where(ImageLocationRow.is_online.is_(True))
                .order_by(
                    ImageRow.id.asc(),
                    ImageLocationRow.last_seen_at.desc(),
                    ImageLocationRow.absolute_path.asc(),
                    ImageArtifactRow.kind.asc(),
                    ImageArtifactRow.variant.asc(),
                )
            ).all()
            selected_location: dict[str, str] = {}
            sources: dict[str, tuple[ImageRow, ImageLocationRow, list[ArtifactDescriptor]]] = {}
            artifact_ids: dict[str, set[str]] = {}
            for image, location, artifact in rows:
                if image.id not in selected_location:
                    if len(selected_location) >= limit:
                        continue
                    selected_location[image.id] = location.id
                    sources[image.id] = (image, location, [])
                    artifact_ids[image.id] = set()
                if selected_location.get(image.id) != location.id or artifact is None:
                    continue
                if artifact.id in artifact_ids[image.id]:
                    continue
                artifact_ids[image.id].add(artifact.id)
                sources[image.id][2].append(
                    ArtifactDescriptor(
                        kind=artifact.kind,
                        variant=artifact.variant,
                        cache_version=artifact.cache_version,
                        relative_path=artifact.relative_path,
                        width=artifact.width,
                        height=artifact.height,
                        byte_size=artifact.byte_size,
                        content_hash=artifact.content_hash,
                    )
                )
            return [
                AnalysisSource(
                    image_id=image.id,
                    absolute_path=Path(location.absolute_path),
                    media_type=image.media_type,
                    width=image.width or 0,
                    height=image.height or 0,
                    frame_count=image.frame_count or 1,
                    artifacts=tuple(artifacts),
                )
                for image, location, artifacts in sources.values()
            ]


class SqlAlchemyFeatureRepository:
    def __init__(self, session_factory: sessionmaker[Session]) -> None:
        self._session_factory = session_factory

    @staticmethod
    def _feature(row: FeatureRow) -> StoredFeature:
        return StoredFeature(
            image_id=row.image_id,
            kind=row.kind,
            space_key=row.space_key or row.version,
            payload=row.payload_json,
            vector_blob=row.vector_blob,
            dimension=row.dimension,
            dtype=row.dtype,
            l2_norm=row.l2_norm,
            model_run_id=row.model_run_id,
        )

    def get(self, image_id: str, kind: str, space_key: str) -> StoredFeature | None:
        with self._session_factory() as session:
            row = session.scalar(
                select(FeatureRow).where(
                    FeatureRow.image_id == image_id,
                    FeatureRow.kind == kind,
                    FeatureRow.version == space_key,
                )
            )
            return None if row is None else self._feature(row)

    def get_many(self, image_ids: list[str], kind: str, space_key: str) -> dict[str, StoredFeature]:
        if not image_ids:
            return {}
        with self._session_factory() as session:
            rows = session.scalars(
                select(FeatureRow).where(
                    FeatureRow.image_id.in_(image_ids),
                    FeatureRow.kind == kind,
                    FeatureRow.version == space_key,
                )
            ).all()
            return {row.image_id: self._feature(row) for row in rows}

    def get_many_preferred(
        self,
        image_ids: list[str],
        kind: str,
        preferred_space_key: str,
    ) -> dict[str, StoredFeature]:
        if not image_ids:
            return {}
        with self._session_factory() as session:
            rows = session.scalars(
                select(FeatureRow)
                .where(
                    FeatureRow.image_id.in_(image_ids),
                    FeatureRow.kind == kind,
                )
                .order_by(
                    FeatureRow.image_id.asc(),
                    case((FeatureRow.version == preferred_space_key, 0), else_=1),
                    FeatureRow.created_at.desc(),
                )
            ).all()
            selected: dict[str, StoredFeature] = {}
            for row in rows:
                selected.setdefault(row.image_id, self._feature(row))
            return selected

    def save(self, feature: StoredFeature) -> StoredFeature:
        with self._session_factory.begin() as session:
            row = session.scalar(
                select(FeatureRow).where(
                    FeatureRow.image_id == feature.image_id,
                    FeatureRow.kind == feature.kind,
                    FeatureRow.version == feature.space_key,
                )
            )
            if row is None:
                row = FeatureRow(
                    id=str(uuid4()),
                    image_id=feature.image_id,
                    kind=feature.kind,
                    version=feature.space_key,
                    space_key=feature.space_key,
                )
                session.add(row)
            row.payload_json = feature.payload
            row.vector_blob = feature.vector_blob
            row.dimension = feature.dimension
            row.dtype = feature.dtype
            row.l2_norm = feature.l2_norm
            row.model_run_id = feature.model_run_id
            session.flush()
            return self._feature(row)

    def list_vectors(self, kind: str, space_key: str) -> list[VectorRecord]:
        with self._session_factory() as session:
            rows = session.scalars(
                select(FeatureRow)
                .where(
                    FeatureRow.kind == kind,
                    FeatureRow.space_key == space_key,
                    FeatureRow.vector_blob.is_not(None),
                    FeatureRow.dimension.is_not(None),
                )
                .order_by(FeatureRow.image_id.asc())
            ).all()
            return [
                VectorRecord(row.image_id, row.vector_blob or b"", row.dimension or 0)
                for row in rows
            ]

    def existing_image_ids(self, kind: str, space_key: str) -> set[str]:
        with self._session_factory() as session:
            return set(
                session.scalars(
                    select(FeatureRow.image_id).where(
                        FeatureRow.kind == kind,
                        FeatureRow.version == space_key,
                    )
                ).all()
            )

    def begin_model_run(
        self,
        job_id: str,
        provider_kind: str,
        provider_profile: str,
        model: str,
        prompt_version: str | None,
    ) -> str:
        run_id = str(uuid4())
        with self._session_factory.begin() as session:
            session.add(
                ModelRunRow(
                    id=run_id,
                    job_id=job_id,
                    provider_kind=provider_kind,
                    provider_profile=provider_profile,
                    model=model,
                    prompt_version=prompt_version,
                    status="RUNNING",
                )
            )
        return run_id

    def finish_model_run(
        self,
        run_id: str,
        status: str,
        *,
        latency_ms: float,
        error_type: str | None = None,
    ) -> None:
        with self._session_factory.begin() as session:
            row = session.get(ModelRunRow, run_id)
            if row is None:
                return
            row.status = status
            row.latency_ms = latency_ms
            row.error_type = error_type
            row.completed_at = utc_now()

    def commit_content_result(
        self,
        *,
        run_id: str,
        latency_ms: float,
        job_id: str,
        feature: StoredFeature | None,
        transitions: tuple[tuple[JobState, float | None], ...],
        run_status: str = "COMPLETED",
        error_type: str | None = None,
        error_message: str | None = None,
        retry_delay: int | None = None,
    ) -> JobSnapshot | None:
        with self._session_factory.begin() as session:
            run = session.get(ModelRunRow, run_id)
            job = session.get(JobRow, job_id)
            if run is None:
                return None
            if job is None:
                run.status = "FAILED"
                run.latency_ms = latency_ms
                run.error_type = "JOB_NOT_FOUND"
                run.completed_at = utc_now()
                return None
            current = _snapshot(job)
            if current.state is JobState.CANCELLED:
                run.status = "CANCELLED"
                run.latency_ms = latency_ms
                run.completed_at = utc_now()
                return current

            run.status = run_status
            run.latency_ms = latency_ms
            run.error_type = error_type
            run.completed_at = utc_now()
            if feature is not None:
                row = session.scalar(
                    select(FeatureRow).where(
                        FeatureRow.image_id == feature.image_id,
                        FeatureRow.kind == feature.kind,
                        FeatureRow.version == feature.space_key,
                    )
                )
                if row is None:
                    row = FeatureRow(
                        id=str(uuid4()),
                        image_id=feature.image_id,
                        kind=feature.kind,
                        version=feature.space_key,
                        space_key=feature.space_key,
                    )
                    session.add(row)
                row.payload_json = feature.payload
                row.vector_blob = feature.vector_blob
                row.dimension = feature.dimension
                row.dtype = feature.dtype
                row.l2_norm = feature.l2_norm
                row.model_run_id = run_id

            for index, (target, progress) in enumerate(transitions):
                current = current.transition(
                    target,
                    progress=progress,
                    error_type=error_type,
                    error_message=error_message,
                    retry_delay=retry_delay if index == 0 else None,
                )
                job.state = current.state.value
                job.progress = current.progress
                job.error_type = current.error_type
                job.error_message = current.error_message
                job.next_attempt_at = current.next_attempt_at
                job.updated_at = current.updated_at
                if target in {JobState.PREPROCESSING, JobState.ANNOTATING, JobState.EMBEDDING}:
                    job.attempt_count += 1
                    current = _snapshot(job)
            session.flush()
            return _snapshot(job)

    def delete_stale_model_runs(self) -> int:
        with self._session_factory.begin() as session:
            result = session.execute(delete(ModelRunRow).where(ModelRunRow.status == "RUNNING"))
            return int(cast(Any, result).rowcount or 0)
