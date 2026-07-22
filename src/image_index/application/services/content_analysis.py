from __future__ import annotations

import hashlib
import logging
import mimetypes
import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import cast

from image_index.application.config import AppConfig, ProviderProfile
from image_index.application.dto import (
    AnalysisSource,
    ContentAnalysisEvent,
    ContentAnnotation,
    EmbeddingRequest,
    EmbeddingResult,
    ImagePayload,
    RemoteActivity,
    StoredFeature,
    VisionRequest,
)
from image_index.application.features import encode_float32, feature_space_key
from image_index.application.ports import (
    CatalogRepository,
    FeatureRepository,
    JobRepository,
    MultimodalEmbeddingProvider,
    ReadOnlyImageSource,
    VisionProvider,
)
from image_index.application.provider_errors import ProviderError, ProviderErrorType
from image_index.domain.jobs import (
    JobSnapshot,
    JobState,
    make_idempotency_key,
    retry_delay_seconds,
    utc_now,
)

LOGGER = logging.getLogger(__name__)
PROMPT_VERSION = "content-prompt-v2"
SCHEMA_VERSION = "content-schema-v1"
ANNOTATION_KIND = "content_annotation"
EMBEDDING_KIND = "content_embedding"


@dataclass(frozen=True, slots=True)
class _CallContext:
    job_id: str
    image_id: str
    stage: JobState
    source: AnalysisSource
    space_key: str
    provider: VisionProvider | MultimodalEmbeddingProvider
    provider_profile: str
    model: str
    prompt: str | None = None
    prompt_version: str | None = None


@dataclass(frozen=True, slots=True)
class _CallOutcome:
    run_id: str | None
    result: ContentAnnotation | EmbeddingResult | None
    error: BaseException | None
    latency_ms: float


class ContentAnalysisService:
    """Durable, bounded coordinator for content Provider calls.

    Database jobs are the pending queue. Only calls that own both a global and a
    Provider-specific slot become Futures, so image bytes never accumulate in memory.
    """

    def __init__(
        self,
        *,
        config: AppConfig,
        catalog_repository: CatalogRepository,
        feature_repository: FeatureRepository,
        job_repository: JobRepository,
        image_source: ReadOnlyImageSource,
        cache_dir: Path,
        vision_provider: VisionProvider,
        embedding_provider: MultimodalEmbeddingProvider,
    ) -> None:
        self._config = config
        self._catalog = catalog_repository
        self._features = feature_repository
        self._jobs = job_repository
        self._image_source = image_source
        self._cache_dir = cache_dir
        self._prompt = config.content_analysis.prompt
        self._prompt_fingerprint = self._fingerprint(self._prompt)
        self._vision = vision_provider
        self._embedding = embedding_provider
        self._executor = ThreadPoolExecutor(max_workers=16, thread_name_prefix="content-provider")
        self._active: dict[Future[_CallOutcome], _CallContext] = {}
        self._source_ids: list[str] = []
        self._jobs_by_image: dict[str, JobSnapshot] = {}
        self._annotation_ids: set[str] = set()
        self._embedding_ids: set[str] = set()
        self._events: queue.SimpleQueue[ContentAnalysisEvent] = queue.SimpleQueue()
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._started = False
        self._rebuild_requested = True
        self._last_rebuild = 0.0
        self._external_active = 0
        self._http_active = 0
        self._batch_steps: dict[tuple[str, str, int], str] = {}
        self._batch_completed: set[tuple[str, str, int]] = set()
        self._batch_failed: set[tuple[str, str, int]] = set()
        self._batch_finished_at: float | None = None
        self._refresh_spaces()
        self._thread = threading.Thread(
            target=self._run,
            name="content-coordinator",
            daemon=True,
        )

    def _refresh_spaces(self) -> None:
        vision = self._active_profile(self._config.providers.vision)
        embedding = self._active_profile(self._config.providers.embedding)
        self.annotation_space_key = feature_space_key(
            vision,
            prompt_version=self.effective_prompt_version,
            schema_version=SCHEMA_VERSION,
            preprocess_version=self._config.preprocessing.cache_version,
            dimension=0,
            normalization="none",
            provider_name=self._config.providers.vision.active_profile,
        )
        self.embedding_space_key = feature_space_key(
            embedding,
            prompt_version="none",
            schema_version="embedding-v1",
            preprocess_version=self._config.preprocessing.cache_version,
            dimension=embedding.expected_dimension or 2048,
            provider_name=self._config.providers.embedding.active_profile,
        )

    @staticmethod
    def _fingerprint(prompt: str) -> str:
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]

    @property
    def effective_prompt_version(self) -> str:
        return f"{PROMPT_VERSION}:{self._prompt_fingerprint}"

    @staticmethod
    def _active_profile(group: object) -> ProviderProfile:
        active = group.active_profile  # type: ignore[attr-defined]
        return group.profiles[active]  # type: ignore[attr-defined]

    @property
    def _feature_version(self) -> str:
        return f"{self.annotation_space_key}:{self.embedding_space_key}"

    def start(self) -> None:
        if self._started:
            return
        self._features.delete_stale_model_runs()
        self._jobs.prepare_content_jobs(self._feature_version)
        self._started = True
        self._thread.start()

    def request_rebuild(self) -> None:
        with self._lock:
            self._rebuild_requested = True
        self._wake.set()

    def update_config(
        self,
        config: AppConfig,
        vision_provider: VisionProvider,
        embedding_provider: MultimodalEmbeddingProvider,
    ) -> None:
        feature_space_changed = False
        with self._lock:
            old_spaces = (self.annotation_space_key, self.embedding_space_key)
            self._config = config
            self._prompt = config.content_analysis.prompt
            self._prompt_fingerprint = self._fingerprint(self._prompt)
            self._vision = vision_provider
            self._embedding = embedding_provider
            self._refresh_spaces()
            if old_spaces != (self.annotation_space_key, self.embedding_space_key):
                self._clear_batch_locked()
                self._rebuild_requested = True
                feature_space_changed = True
        if feature_space_changed:
            self._jobs.prepare_content_jobs(self._feature_version)
        self._wake.set()

    @staticmethod
    def _artifact_media_type(path: Path) -> str:
        return mimetypes.guess_type(path.name)[0] or "image/png"

    def _artifact_payloads(
        self, source: AnalysisSource, kinds: set[str]
    ) -> tuple[ImagePayload, ...]:
        selected = [artifact for artifact in source.artifacts if artifact.kind in kinds]
        return tuple(
            ImagePayload(
                self._image_source.read_bytes(self._cache_dir / artifact.relative_path),
                self._artifact_media_type(Path(artifact.relative_path)),
                artifact.kind,
            )
            for artifact in selected
        )

    def _vision_images(self, source: AnalysisSource) -> tuple[ImagePayload, ...]:
        special = self._artifact_payloads(source, {"animation_frame", "long_slice"})
        if special:
            return special
        preview = self._artifact_payloads(source, {"preview"})
        if preview:
            return preview[:1]
        return (
            ImagePayload(self._image_source.read_bytes(source.absolute_path), source.media_type),
        )

    def _embedding_images(self, source: AnalysisSource) -> tuple[ImagePayload, ...]:
        special = self._artifact_payloads(source, {"animation_frame", "long_slice"})
        if special:
            return special
        return (
            ImagePayload(self._image_source.read_bytes(source.absolute_path), source.media_type),
        )

    @staticmethod
    def _embedding_request_count(source: AnalysisSource) -> int:
        special = sum(
            artifact.kind in {"animation_frame", "long_slice"} for artifact in source.artifacts
        )
        return max(1, special)

    def _stage_keys(
        self, source: AnalysisSource, stage: JobState
    ) -> tuple[tuple[str, str, int], ...]:
        count = 1 if stage is JobState.ANNOTATING else self._embedding_request_count(source)
        name = "vision" if stage is JobState.ANNOTATING else "embedding"
        return tuple((source.image_id, name, index) for index in range(count))

    def _register_stage_locked(self, source: AnalysisSource, stage: JobState) -> None:
        label = (
            f"分析 {source.absolute_path.name}"
            if stage is JobState.ANNOTATING
            else f"生成 {source.absolute_path.name} 向量"
        )
        for key in self._stage_keys(source, stage):
            self._batch_steps.setdefault(key, label)
        self._batch_finished_at = None

    def _mark_stage_progress(self, source: AnalysisSource, stage: JobState, completed: int) -> None:
        keys = self._stage_keys(source, stage)
        with self._lock:
            self._batch_completed.update(keys[:completed])
            self._batch_failed.difference_update(keys[:completed])
        self._events.put(ContentAnalysisEvent("activity_changed"))

    def _mark_stage_failed(self, source: AnalysisSource, stage: JobState) -> None:
        keys = self._stage_keys(source, stage)
        with self._lock:
            failed = next((key for key in keys if key not in self._batch_completed), keys[-1])
            self._batch_failed.add(failed)
        self._events.put(ContentAnalysisEvent("activity_changed"))

    def _clear_batch_locked(self) -> None:
        self._batch_steps.clear()
        self._batch_completed.clear()
        self._batch_failed.clear()
        self._batch_finished_at = None

    def _rebuild_work(self) -> None:
        started = perf_counter()
        sources = self._catalog.list_analysis_sources(limit=100000)
        annotations = self._features.existing_image_ids(ANNOTATION_KIND, self.annotation_space_key)
        embeddings = self._features.existing_image_ids(EMBEDDING_KIND, self.embedding_space_key)
        snapshots = [
            JobSnapshot(
                image_id=source.image_id,
                task_type="content_analysis",
                feature_version=self._feature_version,
                idempotency_key=make_idempotency_key(
                    source.image_id, "content_analysis", self._feature_version
                ),
                max_attempts=max(2, self._config.queue.max_attempts * 2),
            )
            for source in sources
            if source.image_id not in annotations or source.image_id not in embeddings
        ]
        stored = self._jobs.create_or_get_many(snapshots)
        with self._lock:
            self._source_ids = [source.image_id for source in sources]
            self._jobs_by_image = {job.image_id: job for job in stored if job.image_id is not None}
            self._annotation_ids = annotations
            self._embedding_ids = embeddings
            for source in sources:
                if source.image_id not in annotations:
                    self._register_stage_locked(source, JobState.ANNOTATING)
                if source.image_id not in embeddings:
                    self._register_stage_locked(source, JobState.EMBEDDING)
            self._rebuild_requested = False
            self._last_rebuild = time.monotonic()
        LOGGER.info(
            "Content work snapshot rebuilt",
            extra={
                "stage": "content_schedule",
                "pending": len(stored),
                "latency_ms": round((perf_counter() - started) * 1000, 2),
            },
        )
        self._events.put(ContentAnalysisEvent("batch_rebuilt"))

    def _stage_limit(self, stage: JobState) -> int:
        group = (
            self._config.providers.vision
            if stage is JobState.ANNOTATING
            else self._config.providers.embedding
        )
        return group.profiles[group.active_profile].max_concurrency

    def _active_count_locked(self, stage: JobState) -> int:
        return sum(context.stage is stage for context in self._active.values())

    def _global_limit(self) -> int:
        return self._config.providers.max_total_concurrency

    @staticmethod
    def _eligible(job: JobSnapshot) -> bool:
        if job.state in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}:
            return False
        return job.next_attempt_at is None or job.next_attempt_at <= utc_now()

    def _candidate_locked(self, stage: JobState) -> tuple[JobSnapshot, str] | None:
        active_images = {context.image_id for context in self._active.values()}
        for image_id in self._source_ids:
            if image_id in active_images:
                continue
            job = self._jobs_by_image.get(image_id)
            if job is None or not self._eligible(job):
                continue
            if stage is JobState.EMBEDDING:
                if image_id not in self._annotation_ids or image_id in self._embedding_ids:
                    continue
            elif image_id in self._annotation_ids:
                continue
            return job, image_id
        return None

    def _schedule_available(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                if self._config.providers.pause_all_remote:
                    return
                if len(self._active) + self._external_active >= self._global_limit():
                    return
                selected: tuple[JobSnapshot, str, JobState] | None = None
                for stage in (JobState.EMBEDDING, JobState.ANNOTATING):
                    external_embedding = self._external_active if stage is JobState.EMBEDDING else 0
                    if self._active_count_locked(stage) + external_embedding >= self._stage_limit(
                        stage
                    ):
                        continue
                    candidate = self._candidate_locked(stage)
                    if candidate is not None:
                        selected = (*candidate, stage)
                        break
                if selected is None:
                    return
                job, image_id, stage = selected
                source = self._catalog.analysis_source(image_id)
                if source is None:
                    self._source_ids.remove(image_id)
                    continue
                if job.state is not stage:
                    job = self._jobs.transition(
                        str(job.id),
                        stage,
                        progress=0.2 if stage is JobState.ANNOTATING else 0.55,
                    )
                    self._jobs_by_image[image_id] = job
                keys = self._stage_keys(source, stage)
                self._batch_completed.difference_update(keys)
                self._batch_failed.difference_update(keys)
                group = (
                    self._config.providers.vision
                    if stage is JobState.ANNOTATING
                    else self._config.providers.embedding
                )
                profile_name = group.active_profile
                profile = group.profiles[profile_name]
                context = _CallContext(
                    str(job.id),
                    image_id,
                    stage,
                    source,
                    self.annotation_space_key
                    if stage is JobState.ANNOTATING
                    else self.embedding_space_key,
                    self._vision if stage is JobState.ANNOTATING else self._embedding,
                    profile_name,
                    profile.model,
                    self._prompt if stage is JobState.ANNOTATING else None,
                    self.effective_prompt_version if stage is JobState.ANNOTATING else None,
                )
                future = self._executor.submit(self._execute_call, context)
                self._active[future] = context
                future.add_done_callback(lambda _future: self._wake.set())
                LOGGER.debug(
                    "Content Provider slot acquired",
                    extra={
                        "stage": "content_schedule",
                        "provider_kind": (
                            "vision" if stage is JobState.ANNOTATING else "embedding"
                        ),
                        "active_slots": len(self._active) + self._external_active,
                        "global_limit": self._global_limit(),
                    },
                )
            self._events.put(ContentAnalysisEvent("call_started", image_id))

    def _execute_call(self, context: _CallContext) -> _CallOutcome:
        try:
            images = (
                self._vision_images(context.source)
                if context.stage is JobState.ANNOTATING
                else self._embedding_images(context.source)
            )
        except BaseException as error:
            return _CallOutcome(None, None, error, 0.0)
        run_id = self._features.begin_model_run(
            context.job_id,
            "vision" if context.stage is JobState.ANNOTATING else "embedding",
            context.provider_profile,
            context.model,
            context.prompt_version,
        )
        started = perf_counter()
        with self._lock:
            self._http_active += 1
        self._events.put(ContentAnalysisEvent("activity_changed", context.image_id))
        try:
            if context.stage is JobState.ANNOTATING:
                if context.prompt is None or context.prompt_version is None:
                    raise TypeError("vision call context has no prompt")
                vision = cast(VisionProvider, context.provider)
                result: ContentAnnotation | EmbeddingResult = vision.analyze(
                    VisionRequest(
                        images,
                        context.prompt,
                        context.prompt_version,
                        SCHEMA_VERSION,
                    )
                )
            else:
                embedding = cast(MultimodalEmbeddingProvider, context.provider)
                result = embedding.embed(
                    EmbeddingRequest(
                        images,
                        progress_callback=lambda completed, _total: self._mark_stage_progress(
                            context.source, context.stage, completed
                        ),
                    )
                )
            return _CallOutcome(run_id, result, None, (perf_counter() - started) * 1000)
        except BaseException as error:
            return _CallOutcome(run_id, None, error, (perf_counter() - started) * 1000)
        finally:
            with self._lock:
                self._http_active -= 1
            self._events.put(ContentAnalysisEvent("activity_changed", context.image_id))

    def _handle_failure(self, context: _CallContext, outcome: _CallOutcome) -> None:
        error = outcome.error
        error_type = error.error_type.value if isinstance(error, ProviderError) else "UNEXPECTED"
        self._mark_stage_failed(context.source, context.stage)
        current = self._jobs.get(context.job_id)
        if current is None or current.state is JobState.CANCELLED:
            return
        retryable = isinstance(error, ProviderError) and error.retryable
        target = (
            JobState.RETRY_PENDING
            if retryable and current.attempt_count < current.max_attempts
            else JobState.FAILED
        )
        delay = (
            retry_delay_seconds(
                max(current.attempt_count, 1),
                tuple(self._config.queue.retry_delays_seconds),
            )
            if target is JobState.RETRY_PENDING
            else None
        )
        message = str(error) if isinstance(error, Exception) else "内容分析失败"
        if outcome.run_id is None:
            updated = self._jobs.transition(
                context.job_id,
                target,
                error_type=error_type,
                error_message=message,
                retry_delay=delay,
            )
        else:
            committed = self._features.commit_content_result(
                run_id=outcome.run_id,
                latency_ms=outcome.latency_ms,
                job_id=context.job_id,
                feature=None,
                transitions=((target, None),),
                run_status="FAILED",
                error_type=error_type,
                error_message=message,
                retry_delay=delay,
            )
            if committed is None:
                return
            updated = committed
        with self._lock:
            self._jobs_by_image[context.image_id] = updated
        if not isinstance(error, ProviderError):
            LOGGER.error(
                "Unexpected content analysis failure",
                exc_info=(type(error), error, error.__traceback__) if error is not None else None,
            )

    def _handle_success(self, context: _CallContext, outcome: _CallOutcome) -> None:
        current = self._jobs.get(context.job_id)
        if current is None:
            return
        if current.state is JobState.CANCELLED:
            if outcome.run_id is not None:
                self._features.commit_content_result(
                    run_id=outcome.run_id,
                    latency_ms=outcome.latency_ms,
                    job_id=context.job_id,
                    feature=None,
                    transitions=(),
                )
            return
        if outcome.run_id is None:
            raise RuntimeError("Provider result has no model run")
        result = outcome.result
        if context.stage is JobState.ANNOTATING:
            if not isinstance(result, ContentAnnotation):
                raise TypeError("vision result has the wrong type")
            feature = StoredFeature(
                image_id=context.image_id,
                kind=ANNOTATION_KIND,
                space_key=context.space_key,
                payload=result.as_payload(),
                model_run_id=outcome.run_id,
            )
            with self._lock:
                embedding_exists = context.image_id in self._embedding_ids
            transitions = (
                (
                    (JobState.EMBEDDING, 0.55),
                    (JobState.INDEXING, 0.9),
                    (JobState.COMPLETED, 1.0),
                )
                if embedding_exists
                else ((JobState.RETRY_PENDING, 0.55),)
            )
            updated = self._features.commit_content_result(
                run_id=outcome.run_id,
                latency_ms=outcome.latency_ms,
                job_id=context.job_id,
                feature=feature,
                transitions=transitions,
            )
            if updated is None or updated.state is JobState.CANCELLED:
                return
            with self._lock:
                self._annotation_ids.add(context.image_id)
                self._jobs_by_image[context.image_id] = updated
        else:
            if not isinstance(result, EmbeddingResult):
                raise TypeError("embedding result has the wrong type")
            feature = StoredFeature(
                image_id=context.image_id,
                kind=EMBEDDING_KIND,
                space_key=context.space_key,
                vector_blob=encode_float32(result.vector),
                dimension=result.dimension,
                dtype="float32",
                l2_norm=result.l2_norm,
                payload={
                    "normalized": result.normalized,
                    "provider_profile": result.provider_profile,
                    "model": result.model,
                },
                model_run_id=outcome.run_id,
            )
            updated = self._features.commit_content_result(
                run_id=outcome.run_id,
                latency_ms=outcome.latency_ms,
                job_id=context.job_id,
                feature=feature,
                transitions=((JobState.INDEXING, 0.9), (JobState.COMPLETED, 1.0)),
            )
            if updated is None or updated.state is JobState.CANCELLED:
                return
            with self._lock:
                self._embedding_ids.add(context.image_id)
                self._jobs_by_image[context.image_id] = updated
        self._mark_stage_progress(
            context.source,
            context.stage,
            len(self._stage_keys(context.source, context.stage)),
        )
        self._events.put(ContentAnalysisEvent("feature_committed", context.image_id))

    def _handle_completed(self) -> None:
        with self._lock:
            completed = [future for future in self._active if future.done()]
        for future in completed:
            with self._lock:
                context = self._active.pop(future, None)
            if context is None:
                continue
            try:
                outcome = future.result()
                if outcome.error is not None:
                    self._handle_failure(context, outcome)
                else:
                    self._handle_success(context, outcome)
            except Exception:
                LOGGER.exception("Unable to commit content Provider result")
            self._events.put(ContentAnalysisEvent("jobs_changed", context.image_id))

    def _run(self) -> None:
        while not self._stop.is_set():
            self._handle_completed()
            with self._lock:
                rebuild = self._rebuild_requested or time.monotonic() - self._last_rebuild >= 30.0
            if rebuild:
                try:
                    self._rebuild_work()
                except Exception:
                    LOGGER.exception("Unable to rebuild content work snapshot")
                    with self._lock:
                        self._last_rebuild = time.monotonic()
            self._schedule_available()
            self._wake.wait(0.05)
            self._wake.clear()
        self._handle_completed()

    def drain_events(self, limit: int = 64) -> list[ContentAnalysisEvent]:
        events: list[ContentAnalysisEvent] = []
        while len(events) < limit:
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                break
        return events

    def remote_activity(self) -> RemoteActivity:
        with self._lock:
            total = len(self._batch_steps)
            completed = len(self._batch_completed)
            failed = len(self._batch_failed)
            active = self._http_active
            if total == 0:
                return RemoteActivity()
            if completed == total and active == 0:
                if self._batch_finished_at is None:
                    self._batch_finished_at = perf_counter()
                elif perf_counter() - self._batch_finished_at >= 1.2:
                    self._clear_batch_locked()
                    return RemoteActivity()
            task_name = next(iter(self._batch_steps.values())) if total == 1 else "同步内容特征"
            return RemoteActivity(
                visible=True,
                task_name=task_name,
                total_requests=total,
                completed_requests=completed,
                active_requests=active,
                failed_requests=failed,
            )

    def retry(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.task_type != "content_analysis" or job.state is not JobState.FAILED:
            raise ValueError("content analysis job cannot be retried")
        updated = self._jobs.transition(job_id, JobState.RETRY_PENDING)
        if updated.image_id is not None:
            with self._lock:
                self._jobs_by_image[updated.image_id] = updated
                source = self._catalog.analysis_source(updated.image_id)
                if source is not None:
                    self._batch_failed.difference_update(
                        self._stage_keys(
                            source,
                            JobState.ANNOTATING
                            if updated.image_id not in self._annotation_ids
                            else JobState.EMBEDDING,
                        )
                    )
        self._wake.set()

    def cancel(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.task_type != "content_analysis":
            raise ValueError("content analysis job cannot be cancelled")
        if job.state in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}:
            raise ValueError("content analysis job cannot be cancelled")
        updated = self._jobs.transition(job_id, JobState.CANCELLED)
        if updated.image_id is not None:
            with self._lock:
                self._jobs_by_image[updated.image_id] = updated
        self._wake.set()

    def _acquire_external_embedding(self) -> None:
        while not self._stop.is_set():
            with self._lock:
                paused = self._config.providers.pause_all_remote
                has_global = len(self._active) + self._external_active < self._global_limit()
                has_embedding = self._active_count_locked(
                    JobState.EMBEDDING
                ) + self._external_active < self._stage_limit(JobState.EMBEDDING)
                if not paused and has_global and has_embedding:
                    self._external_active += 1
                    return
            time.sleep(0.05)
        raise ProviderError(
            ProviderErrorType.CAPABILITY_ERROR,
            "Content analysis service is stopping",
            retryable=False,
        )

    def embed_external(self, source: AnalysisSource) -> EmbeddingResult:
        if self._config.providers.pause_all_remote:
            raise ProviderError(
                ProviderErrorType.CAPABILITY_ERROR,
                "Provider requests are paused",
                retryable=False,
            )
        self._acquire_external_embedding()
        try:
            images = self._embedding_images(source)
            with self._lock:
                self._http_active += 1
            try:
                return self._embedding.embed(EmbeddingRequest(images))
            finally:
                with self._lock:
                    self._http_active -= 1
        finally:
            with self._lock:
                self._external_active -= 1
            self._wake.set()

    def embed_images(
        self,
        images: tuple[ImagePayload, ...],
        progress_callback: Callable[[int, int], None] | None = None,
    ) -> EmbeddingResult:
        if self._config.providers.pause_all_remote:
            raise ProviderError(
                ProviderErrorType.CAPABILITY_ERROR,
                "Provider requests are paused",
                retryable=False,
            )
        self._acquire_external_embedding()
        try:
            with self._lock:
                self._http_active += 1
            try:
                return self._embedding.embed(EmbeddingRequest(images, progress_callback))
            finally:
                with self._lock:
                    self._http_active -= 1
        finally:
            with self._lock:
                self._external_active -= 1
            self._wake.set()

    def shutdown(self) -> None:
        self._stop.set()
        self._wake.set()
        if self._started:
            self._thread.join(timeout=2.0)
        self._executor.shutdown(wait=False, cancel_futures=True)
