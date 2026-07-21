from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage
from ruamel.yaml import YAML

from image_index.application.config import AppConfig, WatchedRootConfig
from image_index.application.services.ingestion import IngestionService
from image_index.infrastructure.database import (
    SqlAlchemyCatalogRepository,
    SqlAlchemyJobRepository,
    initialize_database,
)
from image_index.infrastructure.filesystem import AtomicArtifactStore, RootWatcherService
from image_index.worker.gateway import SpawnWorkerGateway


def _default_config(project_root: Path) -> AppConfig:
    with (project_root / "config/default.yaml").open("r", encoding="utf-8") as handle:
        return AppConfig.model_validate(YAML(typ="safe").load(handle))


def _source_snapshot(path: Path) -> tuple[int, int, str]:
    info = path.stat()
    return info.st_size, info.st_mtime_ns, hashlib.sha256(path.read_bytes()).hexdigest()


def _drive(
    service: IngestionService,
    worker: SpawnWorkerGateway,
    predicate: Callable[[], bool],
) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        service.tick()
        worker.drain(service.handle_worker_event)
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("ingestion pipeline did not reach expected state")


@pytest.mark.integration
def test_generated_image_runs_end_to_end_and_move_reuses_record(
    project_root: Path, tmp_path: Path
) -> None:
    library = tmp_path / "library"
    library.mkdir()
    source = library / "incoming.png"
    image = QImage(480, 300, QImage.Format.Format_RGB32)
    image.fill(QColor(16, 96, 192))
    assert image.save(str(source))
    before = _source_snapshot(source)

    config = _default_config(project_root).model_copy(deep=True)
    root_id = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"
    config.paths.watched_roots = [WatchedRootConfig(id=root_id, path=str(library))]
    config.ingestion.stability_window_seconds = 0
    config.ingestion.poll_interval_seconds = 0.01
    config.ingestion.quick_hash_sample_bytes = 4096
    config.preprocessing.thumbnail_edges = [256, 768]
    cache = tmp_path / "cache"
    runtime = initialize_database(project_root, tmp_path / "catalog.sqlite3")
    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    jobs = SqlAlchemyJobRepository(runtime.session_factory)
    worker = SpawnWorkerGateway(capacity=32)
    service = IngestionService(
        config=config,
        watcher=RootWatcherService(capacity=32),
        catalog_repository=catalog,
        job_repository=jobs,
        worker=worker,
        artifact_store=AtomicArtifactStore(cache),
        cache_dir=cache,
    )
    worker.start()
    service.start()
    try:
        _drive(service, worker, lambda: len(service.catalog()) == 1)
        first = service.catalog()[0]
        assert first.title == "incoming.png"
        assert first.thumbnail_url.startswith("image://thumb/")
        assert _source_snapshot(source) == before
        thumbnail = cache / first.thumbnail_url.removeprefix("image://thumb/")
        assert thumbnail.is_file()

        thumbnail.write_bytes(b"broken")
        service.rescan(root_id)
        _drive(service, worker, lambda: thumbnail.read_bytes() != b"broken")
        assert any(job.task_type == "artifact_repair" for job in jobs.list_recent())
        assert _source_snapshot(source) == before

        moved = library / "renamed.png"
        source.rename(moved)
        catalog.mark_offline(root_id, source)
        service.rescan(root_id)
        _drive(
            service,
            worker,
            lambda: bool(service.catalog()) and service.catalog()[0].title == "renamed.png",
        )
        restored = service.catalog()[0]
        assert restored.image_id == first.image_id
        assert _source_snapshot(moved) == before

        payload = moved.read_bytes()
        moved.unlink()
        service.rescan(root_id)
        _drive(service, worker, lambda: service.catalog() == [])

        temporary = library / "download.crdownload"
        temporary.write_bytes(payload)
        service.rescan(root_id)
        for _ in range(5):
            service.tick()
            time.sleep(0.02)
        assert service.catalog() == []
        final = library / "download.png"
        temporary.rename(final)
        service.rescan(root_id)
        _drive(service, worker, lambda: len(service.catalog()) == 1)
        assert service.catalog()[0].image_id == first.image_id
    finally:
        service.shutdown()
        worker.shutdown()
        runtime.engine.dispose()
