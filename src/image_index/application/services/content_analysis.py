from __future__ import annotations

import hashlib
import logging
import mimetypes
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Any

from image_index.application.config import AppConfig, ProviderProfile
from image_index.application.dto import (
    AnalysisSource,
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
PROMPT_VERSION = "content-prompt-v1"
SCHEMA_VERSION = "content-schema-v1"
ANNOTATION_KIND = "content_annotation"
EMBEDDING_KIND = "content_embedding"


class ContentAnalysisService:
    def __init__(
        self,
        *,
        config: AppConfig,
        catalog_repository: CatalogRepository,
        feature_repository: FeatureRepository,
        job_repository: JobRepository,
        image_source: ReadOnlyImageSource,
        cache_dir: Path,
        prompt: str,
        vision_provider: VisionProvider,
        embedding_provider: MultimodalEmbeddingProvider,
    ) -> None:
        self._config = config
        self._catalog = catalog_repository
        self._features = feature_repository
        self._jobs = job_repository
        self._image_source = image_source
        self._cache_dir = cache_dir
        self._prompt = prompt
        self._prompt_fingerprint = hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]
        self._vision = vision_provider
        self._embedding = embedding_provider
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="content-provider")
        self._active: dict[Future[Any], tuple[str, str, JobState, str, float, str]] = {}
        self._activity_lock = Lock()
        self._batch_steps: dict[tuple[str, str, int], str] = {}
        self._batch_completed: set[tuple[str, str, int]] = set()
        self._batch_failed: set[tuple[str, str, int]] = set()
        self._batch_finished_at: float | None = None
        self._reset_batch_when_idle = False
        self._refresh_spaces()

    def _refresh_spaces(self) -> None:
        vision = self._active_profile(self._config.providers.vision)
        embedding = self._active_profile(self._config.providers.embedding)
        self.annotation_space_key = feature_space_key(
            vision,
            prompt_version=f"{PROMPT_VERSION}:{self._prompt_fingerprint}",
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
    def _active_profile(group: object) -> ProviderProfile:
        active = group.active_profile  # type: ignore[attr-defined]
        return group.profiles[active]  # type: ignore[attr-defined]

    def update_config(
        self,
        config: AppConfig,
        vision_provider: VisionProvider,
        embedding_provider: MultimodalEmbeddingProvider,
    ) -> None:
        old_spaces = (self.annotation_space_key, self.embedding_space_key)
        self._config = config
        self._vision = vision_provider
        self._embedding = embedding_provider
        self._refresh_spaces()
        if old_spaces != (self.annotation_space_key, self.embedding_space_key):
            with self._activity_lock:
                if self._active:
                    self._reset_batch_when_idle = True
                else:
                    self._clear_batch_locked()

    def _clear_batch_locked(self) -> None:
        self._batch_steps.clear()
        self._batch_completed.clear()
        self._batch_failed.clear()
        self._batch_finished_at = None
        self._reset_batch_when_idle = False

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
        stage_name = "vision" if stage is JobState.ANNOTATING else "embedding"
        return tuple((source.image_id, stage_name, index) for index in range(count))

    def _register_stage(self, source: AnalysisSource, stage: JobState) -> None:
        task_name = (
            f"分析 {source.absolute_path.name}"
            if stage is JobState.ANNOTATING
            else f"生成 {source.absolute_path.name} 向量"
        )
        with self._activity_lock:
            for key in self._stage_keys(source, stage):
                self._batch_steps.setdefault(key, task_name)
            self._batch_finished_at = None

    def _start_stage_activity(self, source: AnalysisSource, stage: JobState) -> None:
        self._register_stage(source, stage)
        keys = self._stage_keys(source, stage)
        with self._activity_lock:
            self._batch_completed.difference_update(keys)
            self._batch_failed.difference_update(keys)

    def _mark_stage_progress(self, source: AnalysisSource, stage: JobState, completed: int) -> None:
        keys = self._stage_keys(source, stage)
        with self._activity_lock:
            self._batch_completed.update(keys[:completed])
            self._batch_failed.difference_update(keys[:completed])

    def _mark_stage_failed(self, source: AnalysisSource, stage: JobState) -> None:
        keys = self._stage_keys(source, stage)
        with self._activity_lock:
            failed = next((key for key in keys if key not in self._batch_completed), keys[-1])
            self._batch_failed.add(failed)

    def _discover_batch(self) -> None:
        for item in self._catalog.list_catalog(limit=100000):
            annotation = self._features.get(
                item.image_id, ANNOTATION_KIND, self.annotation_space_key
            )
            embedding = self._features.get(item.image_id, EMBEDDING_KIND, self.embedding_space_key)
            if annotation is not None and embedding is not None:
                continue
            key = make_idempotency_key(
                item.image_id,
                "content_analysis",
                f"{self.annotation_space_key}:{self.embedding_space_key}",
            )
            job = self._jobs.create_or_get(
                JobSnapshot(
                    image_id=item.image_id,
                    task_type="content_analysis",
                    feature_version=f"{self.annotation_space_key}:{self.embedding_space_key}",
                    idempotency_key=key,
                    max_attempts=max(2, self._config.queue.max_attempts * 2),
                )
            )
            if job.state in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}:
                continue
            source = self._catalog.analysis_source(item.image_id)
            if source is None:
                continue
            if annotation is None:
                self._register_stage(source, JobState.ANNOTATING)
            if embedding is None:
                self._register_stage(source, JobState.EMBEDDING)

    def remote_activity(self) -> RemoteActivity:
        with self._activity_lock:
            total = len(self._batch_steps)
            completed = len(self._batch_completed)
            failed = len(self._batch_failed)
            if total == 0:
                return RemoteActivity()
            if completed == total and not self._active:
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
                active_requests=len(self._active),
                failed_requests=failed,
            )

    def _submit_stage(self, job: JobSnapshot, source: AnalysisSource, stage: JobState) -> None:
        self._start_stage_activity(source, stage)
        group = (
            self._config.providers.vision
            if stage is JobState.ANNOTATING
            else self._config.providers.embedding
        )
        profile_name = group.active_profile
        profile = group.profiles[profile_name]
        run_id = self._features.begin_model_run(
            str(job.id),
            "vision" if stage is JobState.ANNOTATING else "embedding",
            profile_name,
            profile.model,
            PROMPT_VERSION if stage is JobState.ANNOTATING else None,
        )
        if stage is JobState.ANNOTATING:
            future = self._executor.submit(
                self._vision.analyze,
                VisionRequest(
                    self._vision_images(source), self._prompt, PROMPT_VERSION, SCHEMA_VERSION
                ),
            )
        else:
            future = self._executor.submit(
                self._embedding.embed,
                EmbeddingRequest(
                    self._embedding_images(source),
                    progress_callback=lambda completed, _total: self._mark_stage_progress(
                        source, stage, completed
                    ),
                ),
            )
        space_key = (
            self.annotation_space_key if stage is JobState.ANNOTATING else self.embedding_space_key
        )
        self._active[future] = (
            str(job.id),
            source.image_id,
            stage,
            run_id,
            perf_counter(),
            space_key,
        )

    def _handle_completed(self) -> bool:
        changed = False
        for future, context in list(self._active.items()):
            if not future.done():
                continue
            del self._active[future]
            job_id, image_id, stage, run_id, started, space_key = context
            latency_ms = (perf_counter() - started) * 1000
            changed = True
            try:
                result = future.result()
            except ProviderError as error:
                source = self._catalog.analysis_source(image_id)
                if source is not None:
                    self._mark_stage_failed(source, stage)
                self._features.finish_model_run(
                    run_id,
                    "FAILED",
                    latency_ms=latency_ms,
                    error_type=error.error_type.value,
                )
                current = self._jobs.get(job_id)
                if current is None:
                    continue
                target = (
                    JobState.RETRY_PENDING
                    if error.retryable and current.attempt_count < current.max_attempts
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
                self._jobs.transition(
                    job_id,
                    target,
                    error_type=error.error_type.value,
                    error_message=str(error),
                    retry_delay=delay,
                )
                continue
            except Exception:
                source = self._catalog.analysis_source(image_id)
                if source is not None:
                    self._mark_stage_failed(source, stage)
                LOGGER.exception("Unexpected content analysis failure")
                self._features.finish_model_run(
                    run_id,
                    "FAILED",
                    latency_ms=latency_ms,
                    error_type="UNEXPECTED",
                )
                self._jobs.transition(
                    job_id,
                    JobState.FAILED,
                    error_type="UNEXPECTED",
                    error_message="内容分析发生未预期错误",
                )
                continue
            self._features.finish_model_run(run_id, "COMPLETED", latency_ms=latency_ms)
            source = self._catalog.analysis_source(image_id)
            if source is not None:
                self._mark_stage_progress(source, stage, len(self._stage_keys(source, stage)))
            if stage is JobState.ANNOTATING:
                assert isinstance(result, ContentAnnotation)
                self._features.save(
                    StoredFeature(
                        image_id=image_id,
                        kind=ANNOTATION_KIND,
                        space_key=space_key,
                        payload=result.as_payload(),
                        model_run_id=run_id,
                    )
                )
                self._jobs.transition(job_id, JobState.EMBEDDING, progress=0.55)
            else:
                assert isinstance(result, EmbeddingResult)
                self._features.save(
                    StoredFeature(
                        image_id=image_id,
                        kind=EMBEDDING_KIND,
                        space_key=space_key,
                        vector_blob=encode_float32(result.vector),
                        dimension=result.dimension,
                        dtype="float32",
                        l2_norm=result.l2_norm,
                        payload={
                            "normalized": result.normalized,
                            "provider_profile": result.provider_profile,
                            "model": result.model,
                        },
                        model_run_id=run_id,
                    )
                )
                self._jobs.transition(job_id, JobState.INDEXING, progress=0.9)
                self._jobs.transition(job_id, JobState.COMPLETED, progress=1.0)
        if not self._active:
            with self._activity_lock:
                if self._reset_batch_when_idle:
                    self._clear_batch_locked()
        return changed

    def tick(self) -> bool:
        changed = self._handle_completed()
        if self._config.providers.pause_all_remote:
            return changed
        with self._activity_lock:
            needs_discovery = not self._batch_steps
        if needs_discovery:
            self._discover_batch()
        active_images = {context[1] for context in self._active.values()}
        for item in self._catalog.list_catalog(limit=100000):
            if item.image_id in active_images:
                continue
            annotation = self._features.get(
                item.image_id, ANNOTATION_KIND, self.annotation_space_key
            )
            embedding = self._features.get(item.image_id, EMBEDDING_KIND, self.embedding_space_key)
            key = make_idempotency_key(
                item.image_id,
                "content_analysis",
                f"{self.annotation_space_key}:{self.embedding_space_key}",
            )
            job = self._jobs.create_or_get(
                JobSnapshot(
                    image_id=item.image_id,
                    task_type="content_analysis",
                    feature_version=f"{self.annotation_space_key}:{self.embedding_space_key}",
                    idempotency_key=key,
                    max_attempts=max(2, self._config.queue.max_attempts * 2),
                )
            )
            if annotation is not None and embedding is not None:
                if job.state is JobState.FAILED:
                    job = self._jobs.transition(str(job.id), JobState.RETRY_PENDING)
                if job.state in {JobState.DISCOVERED, JobState.RETRY_PENDING, JobState.ANNOTATING}:
                    job = self._jobs.transition(str(job.id), JobState.EMBEDDING, progress=0.8)
                if job.state is JobState.EMBEDDING:
                    job = self._jobs.transition(str(job.id), JobState.INDEXING, progress=0.9)
                if job.state is JobState.INDEXING:
                    self._jobs.transition(str(job.id), JobState.COMPLETED, progress=1.0)
                    changed = True
                continue
            if job.state in {JobState.COMPLETED, JobState.CANCELLED}:
                continue
            if job.state is JobState.FAILED:
                continue
            if job.next_attempt_at is not None and job.next_attempt_at > utc_now():
                continue
            source = self._catalog.analysis_source(item.image_id)
            if source is None:
                continue
            stage = JobState.ANNOTATING if annotation is None else JobState.EMBEDDING
            if job.state is not stage:
                job = self._jobs.transition(
                    str(job.id), stage, progress=0.2 if stage is JobState.ANNOTATING else 0.55
                )
            self._submit_stage(job, source, stage)
            changed = True
            if len(self._active) >= 2:
                break
        return changed

    def retry(self, job_id: str) -> None:
        job = self._jobs.get(job_id)
        if job is None or job.task_type != "content_analysis" or job.state is not JobState.FAILED:
            raise ValueError("content analysis job cannot be retried")
        job = self._jobs.transition(job_id, JobState.RETRY_PENDING)
        if job.image_id is None:
            return
        source = self._catalog.analysis_source(job.image_id)
        if source is None:
            return
        if self._features.get(job.image_id, ANNOTATION_KIND, self.annotation_space_key) is None:
            self._register_stage(source, JobState.ANNOTATING)
        if self._features.get(job.image_id, EMBEDDING_KIND, self.embedding_space_key) is None:
            self._register_stage(source, JobState.EMBEDDING)

    def embed_external(self, source: AnalysisSource) -> EmbeddingResult:
        if self._config.providers.pause_all_remote:
            raise ProviderError(
                error_type=ProviderErrorType.CAPABILITY_ERROR,
                message="Provider requests are paused",
                retryable=False,
            )
        return self._embedding.embed(EmbeddingRequest(self._embedding_images(source)))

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
        return self._embedding.embed(EmbeddingRequest(images, progress_callback))

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)
