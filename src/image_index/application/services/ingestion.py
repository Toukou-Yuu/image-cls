from __future__ import annotations

import hashlib
import queue
import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from image_index.application.config import AppConfig, WatchedRootConfig
from image_index.application.ingestion import StabilityTracker
from image_index.application.ports import (
    ArtifactStore,
    CatalogRepository,
    JobRepository,
    RootWatcher,
    WorkerGateway,
)
from image_index.application.worker_protocol import (
    PreprocessFailure,
    PreprocessOptions,
    PreprocessRequest,
    PreprocessResult,
    PreprocessStarted,
    WorkSubmissionStatus,
)
from image_index.domain.ingestion import (
    CatalogItem,
    FileEventKind,
    FileObservation,
    IngestionStatus,
    RootStatus,
    StabilityState,
)
from image_index.domain.jobs import (
    JobSnapshot,
    JobState,
    make_idempotency_key,
    retry_delay_seconds,
    utc_now,
)


@dataclass(frozen=True, slots=True)
class _ScanFound:
    observation: FileObservation
    started_at: datetime


@dataclass(frozen=True, slots=True)
class _ScanComplete:
    root_id: str
    started_at: datetime


class IngestionService:
    def __init__(
        self,
        *,
        config: AppConfig,
        watcher: RootWatcher,
        catalog_repository: CatalogRepository,
        job_repository: JobRepository,
        worker: WorkerGateway,
        artifact_store: ArtifactStore,
        cache_dir: Path,
    ) -> None:
        self._config = config
        self._watcher = watcher
        self._catalog_repository = catalog_repository
        self._job_repository = job_repository
        self._worker = worker
        self._artifact_store = artifact_store
        self._cache_dir = cache_dir
        self._roots = {root.id: root for root in config.paths.watched_roots}
        self._tracker = StabilityTracker(
            stable_seconds=config.ingestion.stability_window_seconds,
            max_wait_seconds=config.ingestion.max_stability_wait_seconds,
        )
        self._candidates: dict[str, tuple[FileObservation, float]] = {}
        self._scan_results: queue.Queue[_ScanFound | _ScanComplete] = queue.Queue(maxsize=4096)
        self._scan_paths: dict[tuple[str, datetime], set[str]] = {}
        self._known_paths_by_root: dict[str, set[str]] = {}
        self._scan_stop = threading.Event()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="library-scan")
        self._scans: dict[str, Future[None]] = {}
        self._active_jobs: dict[str, FileObservation] = {}
        self._queue_backpressured = False
        self._last_reconciliation = 0.0
        self._completed = 0
        self._failed = 0
        self._dirty = True
        self._state_lock = threading.RLock()
        self._ui_events: queue.SimpleQueue[bool] = queue.SimpleQueue()
        self._coordinator_stop = threading.Event()
        self._coordinator_thread: threading.Thread | None = None

    def start(self) -> None:
        self._watcher.start(list(self._roots.values()))
        self.rescan()

    def start_coordinator(self) -> None:
        if self._coordinator_thread is not None:
            return
        self._coordinator_thread = threading.Thread(
            target=self._run_coordinator,
            name="ingestion-coordinator",
            daemon=True,
        )
        self._coordinator_thread.start()

    def _run_coordinator(self) -> None:
        while not self._coordinator_stop.is_set():
            with self._state_lock:
                changed = self.tick()
                if self._worker.drain(self._consume_worker_event):
                    changed = True
            if changed:
                self._ui_events.put(True)
            self._coordinator_stop.wait(0.04)

    def _consume_worker_event(self, event: object) -> None:
        self.handle_worker_event(event)

    def drain_events(self, limit: int = 64) -> int:
        count = 0
        while count < limit:
            try:
                self._ui_events.get_nowait()
            except queue.Empty:
                break
            count += 1
        return count

    def update_config(self, config: AppConfig) -> None:
        with self._state_lock:
            previous = set(self._roots)
            self._config = config
            self._roots = {root.id: root for root in config.paths.watched_roots}
            for removed in previous - set(self._roots):
                self._catalog_repository.mark_root_offline(removed)
                self._known_paths_by_root.pop(removed, None)
            self._tracker = StabilityTracker(
                stable_seconds=config.ingestion.stability_window_seconds,
                max_wait_seconds=config.ingestion.max_stability_wait_seconds,
            )
            self._watcher.update_roots(list(self._roots.values()))
            self.rescan()
            self._dirty = True

    def _put_scan_result(self, result: _ScanFound | _ScanComplete) -> bool:
        while not self._scan_stop.is_set():
            try:
                self._scan_results.put(result, timeout=0.1)
                return True
            except queue.Full:
                continue
        return False

    def _scan(self, root: WatchedRootConfig) -> None:
        started_at = utc_now()
        allowed = set(self._config.ingestion.allowed_extensions)
        temporary = set(self._config.ingestion.temporary_extensions)
        completed = True
        for observation in self._watcher.scan(
            root,
            allowed_extensions=allowed,
            temporary_extensions=temporary,
        ):
            if not self._put_scan_result(_ScanFound(observation, started_at)):
                completed = False
                break
        if completed:
            self._put_scan_result(_ScanComplete(root.id, started_at))

    def rescan(self, root_id: str | None = None) -> None:
        with self._state_lock:
            roots = (
                [self._roots[root_id]]
                if root_id is not None and root_id in self._roots
                else list(self._roots.values())
            )
            for root in roots:
                if not root.enabled:
                    continue
                future = self._scans.get(root.id)
                if future is None or future.done():
                    self._scans[root.id] = self._executor.submit(self._scan, root)
            self._last_reconciliation = time.monotonic()

    def _schedule_path(self, root: WatchedRootConfig, path: Path) -> None:
        suffix = path.suffix.lower()
        if suffix in self._config.ingestion.temporary_extensions:
            return
        if suffix not in self._config.ingestion.allowed_extensions:
            return
        observation = self._watcher.observe(root, path)
        if observation is None:
            return
        self._known_paths_by_root.setdefault(root.id, set()).add(str(path).casefold())
        key = str(path).casefold()
        self._candidates[key] = (observation, time.monotonic())
        self._dirty = True

    def _drain_watcher(self) -> None:
        for event in self._watcher.drain():
            root = self._roots.get(event.root_id)
            if root is None or not root.enabled:
                continue
            if event.kind is FileEventKind.DELETED:
                self._catalog_repository.mark_offline(event.root_id, event.path)
                self._tracker.missing(str(event.path))
                self._candidates.pop(str(event.path).casefold(), None)
                self._known_paths_by_root.setdefault(event.root_id, set()).discard(
                    str(event.path).casefold()
                )
                self._dirty = True
            elif event.kind is FileEventKind.MOVED:
                self._catalog_repository.mark_offline(event.root_id, event.path)
                self._known_paths_by_root.setdefault(event.root_id, set()).discard(
                    str(event.path).casefold()
                )
                if event.destination is not None:
                    self._schedule_path(root, event.destination)
                self._dirty = True
            else:
                self._schedule_path(root, event.path)
        if self._watcher.consume_reconciliation_flag():
            self.rescan()

    def _drain_scans(self) -> None:
        while True:
            try:
                result = self._scan_results.get_nowait()
            except queue.Empty:
                return
            if isinstance(result, _ScanComplete):
                scan_key = (result.root_id, result.started_at)
                self._known_paths_by_root[result.root_id] = self._scan_paths.pop(scan_key, set())
                self._catalog_repository.mark_not_seen(result.root_id, result.started_at)
                self._dirty = True
                continue
            observation = result.observation
            self._scan_paths.setdefault((observation.root_id, result.started_at), set()).add(
                str(observation.absolute_path).casefold()
            )
            self._catalog_repository.note_seen(observation, result.started_at)
            self._candidates[str(observation.absolute_path).casefold()] = (
                observation,
                time.monotonic(),
            )
            self._dirty = True

    def _options(self) -> PreprocessOptions:
        preprocessing = self._config.preprocessing
        return PreprocessOptions(
            cache_dir=self._cache_dir,
            cache_version=preprocessing.cache_version,
            thumbnail_edges=tuple(preprocessing.thumbnail_edges),
            max_edge=preprocessing.max_edge,
            jpeg_quality=preprocessing.jpeg_quality,
            max_pixels=preprocessing.max_pixels,
            allocation_limit_mb=preprocessing.allocation_limit_mb,
            animated_frame_limit=preprocessing.animated_frame_limit,
            long_image_slice_ratio=preprocessing.long_image_slice_ratio,
            long_image_max_slices=preprocessing.long_image_max_slices,
            long_image_slice_overlap=preprocessing.long_image_slice_overlap,
            quick_hash_sample_bytes=self._config.ingestion.quick_hash_sample_bytes,
            timeout_seconds=preprocessing.decode_timeout_seconds,
        )

    def _submit(self, observation: FileObservation) -> bool:
        task_type = "ingest"
        feature_version = self._config.preprocessing.cache_version
        if self._catalog_repository.unchanged(observation):
            artifacts = self._catalog_repository.artifacts_for(
                observation, self._config.preprocessing.cache_version
            )
            required = {"preview", "thumbnail"}
            present = {artifact.kind for artifact in artifacts}
            thumbnail_variants = {
                artifact.variant for artifact in artifacts if artifact.kind == "thumbnail"
            }
            if (
                required <= present
                and set(map(str, self._config.preprocessing.thumbnail_edges)) <= thumbnail_variants
                and all(self._artifact_store.validate(artifact) for artifact in artifacts)
            ):
                return True
            task_type = "artifact_repair"
            feature_version = f"{feature_version}:{self._artifact_store.repair_token(artifacts)}"
        if self._catalog_repository.restore_unchanged(observation) and task_type == "ingest":
            self._dirty = True
            return True
        candidate = hashlib.sha256(
            (
                f"{observation.root_id}:{observation.absolute_path}:"
                f"{observation.byte_size}:{observation.modified_ns}"
            ).encode()
        ).hexdigest()
        key = make_idempotency_key(
            candidate,
            task_type,
            feature_version,
        )
        job = self._job_repository.create_or_get(
            JobSnapshot(
                image_id=candidate,
                task_type=task_type,
                feature_version=feature_version,
                idempotency_key=key,
            )
        )
        if job.state is JobState.COMPLETED:
            return True
        if job.state is JobState.PREPROCESSING:
            if str(job.id) in self._active_jobs:
                return True
            job = self._job_repository.transition(
                str(job.id),
                JobState.RETRY_PENDING,
                error_type="ORPHANED_PREPROCESSING",
                error_message="任务没有对应的活动 Worker 请求，已重新排队",
                retry_delay=0,
            )
        elif job.state is JobState.STABILIZING:
            job = self._job_repository.transition(
                str(job.id),
                JobState.RETRY_PENDING,
                error_type="ORPHANED_STABILIZING",
                error_message="任务稳定阶段被中断，已重新排队",
                retry_delay=0,
            )
        if job.state is JobState.FAILED:
            job = self._job_repository.transition(str(job.id), JobState.RETRY_PENDING)
        if job.next_attempt_at is not None and job.next_attempt_at > utc_now():
            return False
        if job.state in {JobState.RETRY_PENDING, JobState.DISCOVERED}:
            job = self._job_repository.transition(str(job.id), JobState.STABILIZING)
        submission = self._worker.submit(
            PreprocessRequest(str(job.id), observation, self._options())
        )
        if submission is WorkSubmissionStatus.BACKPRESSURE:
            self._queue_backpressured = True
            delay = retry_delay_seconds(
                max(1, job.attempt_count + 1),
                tuple(self._config.queue.retry_delays_seconds),
            )
            self._job_repository.transition(
                str(job.id),
                JobState.RETRY_PENDING,
                error_type="QUEUE_BACKPRESSURE",
                error_message="Worker 队列已满，任务保留并等待重试",
                retry_delay=delay,
            )
            self._dirty = True
            return False
        job = self._job_repository.transition(str(job.id), JobState.PREPROCESSING)
        self._active_jobs[str(job.id)] = observation
        self._dirty = True
        return True

    def _poll_candidates(self, now: float) -> None:
        interval = self._config.ingestion.poll_interval_seconds
        self._queue_backpressured = False
        for key, (previous, next_poll) in list(self._candidates.items()):
            if now < next_poll:
                continue
            root = self._roots.get(previous.root_id)
            if root is None or not root.enabled:
                self._candidates.pop(key, None)
                continue
            current = self._watcher.observe(root, previous.absolute_path)
            if current is None:
                self._tracker.missing(str(previous.absolute_path))
                self._candidates.pop(key, None)
                continue
            state = self._tracker.observe(current, now=now)
            if state is StabilityState.STABLE:
                if self._submit(current):
                    self._candidates.pop(key, None)
                else:
                    self._candidates[key] = (current, now + interval)
                    if self._queue_backpressured:
                        break
            elif state is StabilityState.TIMED_OUT:
                self._candidates.pop(key, None)
                self._failed += 1
                self._dirty = True
            else:
                self._candidates[key] = (current, now + interval)

    def tick(self) -> bool:
        self._drain_watcher()
        self._drain_scans()
        now = time.monotonic()
        self._poll_candidates(now)
        if (
            now - self._last_reconciliation
            >= self._config.ingestion.reconciliation_interval_seconds
        ):
            self.rescan()
        changed = self._dirty
        self._dirty = False
        return changed

    def handle_worker_event(self, event: object) -> bool:
        if isinstance(event, PreprocessStarted):
            return True
        if isinstance(event, PreprocessResult):
            current = self._job_repository.get(event.job_id)
            if current is not None and current.state is JobState.CANCELLED:
                self._active_jobs.pop(event.job_id, None)
                return True
            self._catalog_repository.upsert_ingested(event.observation, event.result)
            self._job_repository.transition(event.job_id, JobState.COMPLETED, progress=1.0)
            self._active_jobs.pop(event.job_id, None)
            self._completed += 1
            self._dirty = True
            return True
        if isinstance(event, PreprocessFailure):
            current = self._job_repository.get(event.job_id)
            if current is not None and current.state is JobState.CANCELLED:
                self._active_jobs.pop(event.job_id, None)
                return True
            target = JobState.RETRY_PENDING if event.retryable else JobState.FAILED
            delay = (
                retry_delay_seconds(
                    current.attempt_count if current is not None else 1,
                    tuple(self._config.queue.retry_delays_seconds),
                )
                if event.retryable
                else None
            )
            self._job_repository.transition(
                event.job_id,
                target,
                error_type=event.error_type,
                error_message=event.message,
                retry_delay=delay,
            )
            observation = self._active_jobs.pop(event.job_id, None)
            if event.retryable and observation is not None:
                self._candidates[str(observation.absolute_path).casefold()] = (
                    observation,
                    time.monotonic() + float(delay or 0),
                )
            self._failed += 1
            self._dirty = True
            return True
        return False

    def retry(self, job_id: str) -> None:
        with self._state_lock:
            job = self._job_repository.get(job_id)
            if job is None or job.task_type not in {"ingest", "artifact_repair"}:
                raise ValueError("ingestion job cannot be retried")
            if job.state is not JobState.FAILED:
                raise ValueError("ingestion job cannot be retried")
            self._job_repository.transition(job_id, JobState.RETRY_PENDING, retry_delay=0)
            self.rescan()
            self._dirty = True

    def cancel(self, job_id: str) -> None:
        with self._state_lock:
            job = self._job_repository.get(job_id)
            if job is None or job.task_type not in {"ingest", "artifact_repair"}:
                raise ValueError("ingestion job cannot be cancelled")
            if job.state in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}:
                raise ValueError("ingestion job cannot be cancelled")
            self._worker.cancel(job_id)
            self._job_repository.transition(job_id, JobState.CANCELLED)
            self._active_jobs.pop(job_id, None)
            self._dirty = True

    def catalog(self, limit: int = 256, offset: int = 0) -> list[CatalogItem]:
        return self._catalog_repository.list_catalog(limit, offset)

    def status(self) -> IngestionStatus:
        with self._state_lock:
            statuses = self._watcher.statuses()
            job_counts = self._job_repository.count_by_state(("ingest", "artifact_repair"))
            summary = self._catalog_repository.summary()
            return IngestionStatus(
                roots=len(self._roots),
                online_roots=sum(status.mode.value in {"native", "polling"} for status in statuses),
                discovered=sum(len(paths) for paths in self._known_paths_by_root.values()),
                stabilizing=len(self._candidates),
                preprocessing=job_counts.get(JobState.PREPROCESSING, 0),
                retry_pending=job_counts.get(JobState.RETRY_PENDING, 0),
                completed=summary.online_locations,
                failed=job_counts.get(JobState.FAILED, 0),
                ready_locations=summary.online_locations,
                unique_images=summary.unique_images,
                duplicate_locations=summary.duplicate_locations,
                reconciliation_required=False,
            )

    def root_statuses(self) -> dict[str, RootStatus]:
        return {status.root_id: status for status in self._watcher.statuses()}

    def shutdown(self) -> None:
        self._coordinator_stop.set()
        if self._coordinator_thread is not None:
            self._coordinator_thread.join(timeout=2.0)
        self._watcher.shutdown()
        self._scan_stop.set()
        self._executor.shutdown(wait=True, cancel_futures=True)
        for job_id in list(self._active_jobs):
            try:
                self._job_repository.transition(
                    job_id,
                    JobState.RETRY_PENDING,
                    error_type="APP_SHUTDOWN",
                    error_message="应用正常退出，任务将在下次启动时恢复",
                    retry_delay=0,
                )
            except (KeyError, ValueError):
                continue
        self._active_jobs.clear()
