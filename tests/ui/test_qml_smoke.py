from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QUrl
from PySide6.QtQml import QQmlApplicationEngine

from image_index.application.services import JobService
from image_index.bootstrap import _load_fonts
from image_index.domain.models import SystemStatus
from image_index.infrastructure.config import ConfigFileRepository
from image_index.infrastructure.database import SqlAlchemyJobRepository, initialize_database
from image_index.ui.mock_image_provider import MockImageProvider
from image_index.ui.viewmodel import AppViewModel


class InlineWorker:
    def start(self) -> None:
        return

    def submit(self, _request: object) -> None:
        return

    def cancel(self, _job_id: str) -> None:
        return

    def drain(self, _callback: Callable[[object], None]) -> int:
        return 0

    def shutdown(self) -> None:
        return


class FixedMetrics:
    def sample(self, *, queue_depth: int, remote_paused: bool) -> SystemStatus:
        return SystemStatus(
            cpu_percent=12,
            ram_percent=34,
            gpu_percent=56,
            gpu_memory_percent=23,
            database_state="WAL / READY",
            queue_depth=queue_depth,
            remote_paused=remote_paused,
        )


@pytest.mark.ui
def test_qml_loads_and_all_pages_switch(
    qapp: object,
    project_root: Path,
    tmp_path: Path,
) -> None:
    font_ready, diagnostic = _load_fonts(project_root)
    assert font_ready, diagnostic
    config_repository = ConfigFileRepository(
        project_root / "config/default.yaml",
        tmp_path / "user-data/config.yaml",
    )
    config_repository.reload()
    runtime = initialize_database(project_root, tmp_path / "ui.sqlite3")
    job_repository = SqlAlchemyJobRepository(runtime.session_factory)
    worker = InlineWorker()
    job_service = JobService(job_repository, worker, max_attempts=3, retry_delays=(1, 5, 30))
    view_model = AppViewModel(
        config_repository=config_repository,
        job_repository=job_repository,
        job_service=job_service,
        worker=worker,
        metrics=FixedMetrics(),
        config_path=config_repository.runtime_path,
    )
    engine = QQmlApplicationEngine()
    engine.addImageProvider("mock", MockImageProvider())
    engine.rootContext().setContextProperty("appViewModel", view_model)
    engine.load(QUrl.fromLocalFile(str(project_root / "src/image_index/ui/qml/Main.qml")))
    try:
        assert engine.rootObjects()
        root = engine.rootObjects()[0]
        assert root.objectName() == "mainWindow"
        for page in range(5):
            view_model.switchPage(page)
            assert view_model.currentPage == page
        assert view_model.galleryModel.rowCount() == 1000
        assert root.findChild(QObject, "saveSettingsButton") is not None
        assert root.findChild(QObject, "rawYamlEditor") is not None
    finally:
        for root_object in engine.rootObjects():
            root_object.close()
        view_model.shutdown()
        runtime.engine.dispose()
