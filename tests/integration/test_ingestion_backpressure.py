from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from image_index.application.config import AppConfig, WatchedRootConfig
from image_index.application.services.ingestion import IngestionService
from image_index.application.worker_protocol import (
    PreprocessRequest,
    PreprocessResult,
    WorkSubmissionStatus,
)
from image_index.domain.ingestion import ImageProbeResult
from image_index.domain.jobs import JobState
from image_index.infrastructure.database import (
    SqlAlchemyCatalogRepository,
    SqlAlchemyJobRepository,
    initialize_database,
)
from image_index.infrastructure.filesystem import AtomicArtifactStore, RootWatcherService


class CapacityWorker:
    def __init__(self, capacity: int) -> None:
        self._capacity = capacity
        self._pending: list[PreprocessRequest] = []

    def start(self) -> None:
        return

    def submit(self, request: object) -> WorkSubmissionStatus:
        if not isinstance(request, PreprocessRequest):
            raise TypeError
        if len(self._pending) >= self._capacity:
            return WorkSubmissionStatus.BACKPRESSURE
        self._pending.append(request)
        return WorkSubmissionStatus.ACCEPTED

    def cancel(self, _job_id: str) -> None:
        return

    def drain(self, callback: Callable[[object], None]) -> int:
        if not self._pending:
            return 0
        request = self._pending.pop(0)
        content_hash = hashlib.sha256(str(request.observation.absolute_path).encode()).hexdigest()
        callback(
            PreprocessResult(
                request.job_id,
                request.observation,
                ImageProbeResult(
                    media_type="image/jpeg",
                    width=32,
                    height=32,
                    frame_count=1,
                    has_alpha=False,
                    quick_fingerprint=content_hash[:32],
                    content_hash=content_hash,
                ),
            )
        )
        return 1

    def shutdown(self) -> None:
        self._pending.clear()


def _config(project_root: Path, library: Path) -> AppConfig:
    with (project_root / "config/default.yaml").open("r", encoding="utf-8") as handle:
        config = AppConfig.model_validate(YAML(typ="safe").load(handle))
    config.paths.watched_roots = [
        WatchedRootConfig(
            id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            path=str(library),
        )
    ]
    config.ingestion.stability_window_seconds = 0
    config.ingestion.poll_interval_seconds = 0.001
    config.queue.retry_delays_seconds = [0]
    return config


@pytest.mark.integration
def test_small_worker_queue_never_orphans_preprocessing_jobs(
    project_root: Path, tmp_path: Path
) -> None:
    library = tmp_path / "library"
    library.mkdir()
    original: dict[Path, bytes] = {}
    for index in range(300):
        path = library / f"image-{index:03d}.jpg"
        payload = f"generated-{index}".encode()
        path.write_bytes(payload)
        original[path] = payload
    (library / "README.md").write_text("not an image", encoding="utf-8")

    runtime = initialize_database(project_root, tmp_path / "backpressure.sqlite3")
    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    jobs = SqlAlchemyJobRepository(runtime.session_factory)
    worker = CapacityWorker(capacity=2)
    cache = tmp_path / "cache"
    service = IngestionService(
        config=_config(project_root, library),
        watcher=RootWatcherService(capacity=32),
        catalog_repository=catalog,
        job_repository=jobs,
        worker=worker,
        artifact_store=AtomicArtifactStore(cache),
        cache_dir=cache,
    )
    service.start()
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline and service.status().ready_locations < 300:
            service.tick()
            worker.drain(service.handle_worker_event)
            time.sleep(0.002)
        status = service.status()
        counts = jobs.count_by_state(("ingest",))
        assert status.discovered == 300
        assert status.ready_locations == 300
        assert status.unique_images == 300
        assert counts.get(JobState.COMPLETED) == 300
        assert counts.get(JobState.PREPROCESSING, 0) == 0
        assert counts.get(JobState.RETRY_PENDING, 0) == 0
        assert all(path.read_bytes() == payload for path, payload in original.items())
    finally:
        service.shutdown()
        worker.shutdown()
        runtime.engine.dispose()


@pytest.mark.integration
def test_graceful_shutdown_marks_queued_work_retryable(project_root: Path, tmp_path: Path) -> None:
    library = tmp_path / "library"
    library.mkdir()
    (library / "queued.jpg").write_bytes(b"generated")
    runtime = initialize_database(project_root, tmp_path / "shutdown.sqlite3")
    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    jobs = SqlAlchemyJobRepository(runtime.session_factory)
    worker = CapacityWorker(capacity=2)
    cache = tmp_path / "cache"
    service = IngestionService(
        config=_config(project_root, library),
        watcher=RootWatcherService(capacity=8),
        catalog_repository=catalog,
        job_repository=jobs,
        worker=worker,
        artifact_store=AtomicArtifactStore(cache),
        cache_dir=cache,
    )
    service.start()
    try:
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            service.tick()
            if jobs.count_by_state(("ingest",)).get(JobState.PREPROCESSING) == 1:
                break
            time.sleep(0.002)
        assert jobs.count_by_state(("ingest",)).get(JobState.PREPROCESSING) == 1
        service.shutdown()
        counts = jobs.count_by_state(("ingest",))
        assert counts.get(JobState.RETRY_PENDING) == 1
        assert counts.get(JobState.PREPROCESSING, 0) == 0
    finally:
        service.shutdown()
        worker.shutdown()
        runtime.engine.dispose()
