from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import (
    QCoreApplication,
    QObject,
    QPointF,
    Qt,
    QUrl,
    qInstallMessageHandler,
)
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from image_index.application.services import JobService
from image_index.application.worker_protocol import WorkSubmissionStatus
from image_index.bootstrap import _load_fonts
from image_index.domain.models import SystemStatus
from image_index.infrastructure.config import ConfigFileRepository
from image_index.infrastructure.database import SqlAlchemyJobRepository, initialize_database
from image_index.ui.mock_image_provider import MockImageProvider
from image_index.ui.models import GalleryListModel
from image_index.ui.viewmodel import AppViewModel


class InlineWorker:
    def start(self) -> None:
        return

    def submit(self, _request: object) -> WorkSubmissionStatus:
        return WorkSubmissionStatus.ACCEPTED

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


class StaticDirectoryPicker:
    def __init__(self, path: Path) -> None:
        self._path = path

    def choose(self) -> str | None:
        return str(self._path)


def _visual_items(item: QQuickItem) -> list[QQuickItem]:
    descendants: list[QQuickItem] = []
    for child in item.childItems():
        descendants.append(child)
        descendants.extend(_visual_items(child))
    return descendants


@pytest.mark.ui
def test_qml_loads_and_all_pages_switch(
    qapp: object,
    project_root: Path,
    tmp_path: Path,
) -> None:
    qml_messages: list[str] = []

    def message_handler(_mode: object, _context: object, message: str) -> None:
        qml_messages.append(message)

    previous_handler = qInstallMessageHandler(message_handler)
    font_ready, diagnostic = _load_fonts(project_root)
    assert font_ready, diagnostic
    config_repository = ConfigFileRepository(
        project_root / "config/default.yaml",
        tmp_path / "user-data/config.yaml",
    )
    config_repository.reload()
    library = tmp_path / "picked-library"
    library.mkdir()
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
        directory_picker=StaticDirectoryPicker(library),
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
        assert root.findChild(QObject, "addWatchRootButton") is not None
        view_model.chooseWatchRoot()
        view_model.switchPage(0)
        gallery_model = view_model.galleryModel
        assert isinstance(gallery_model, GalleryListModel)
        catalog_records = [
            {
                "id": f"catalog-{index}",
                "title": f"图片-{index:03d}.jpg",
                "subtitle": "等待内容分析",
                "imageUrl": f"image://mock/{index % 24}",
                "group": "等待内容分析",
                "similarity": 0.0,
            }
            for index in range(300)
        ]
        view_model._catalog_records = catalog_records
        gallery_model.sync_records(catalog_records)
        root.show()
        for _ in range(5):
            QCoreApplication.processEvents()
        QTest.qWait(100)
        assert view_model.catalogMode == "catalog"
        assert view_model.watchRoots[0]["path"] == str(library)
        catalog_grid = root.findChild(QObject, "catalogGrid")
        assert catalog_grid is not None
        assert root.findChild(QObject, "searchByImageButton") is not None
        assert root.findChild(QObject, "clearImageSearchButton") is not None
        assert root.findChild(QObject, "externalImageDropArea") is not None
        assert root.findChild(QObject, "remoteActivityPanel") is not None
        assert root.findChild(QObject, "remoteSingleTask") is not None
        assert root.findChild(QObject, "remoteBatchProgress") is not None
        assert catalog_grid.property("cellWidth") > 0
        assert catalog_grid.property("count") == 300
        initial_columns = catalog_grid.property("columns")
        assert initial_columns >= 3, (
            catalog_grid.property("width"),
            catalog_grid.property("height"),
            catalog_grid.property("visible"),
        )
        assert isinstance(catalog_grid, QQuickItem)
        visible_cards = [
            item for item in _visual_items(catalog_grid) if item.objectName() == "catalogCard"
        ]
        assert 0 < len(visible_cards) < 300, (
            catalog_grid.property("width"),
            catalog_grid.property("height"),
            catalog_grid.property("visible"),
            qml_messages,
        )
        second_row = next(
            card for card in visible_cards if card.property("index") == initial_columns + 1
        )
        expected_x = (
            second_row.property("index") % initial_columns * catalog_grid.property("cellWidth")
        )
        expected_y = (
            second_row.property("index") // initial_columns * catalog_grid.property("cellHeight")
        )
        assert second_row.x() == pytest.approx(expected_x)
        assert second_row.y() == pytest.approx(expected_y)
        original_position = (second_row.x(), second_row.y())
        click_point = second_row.mapToScene(
            QPointF(second_row.width() / 2, second_row.height() / 2)
        ).toPoint()
        QTest.mousePress(root, Qt.MouseButton.LeftButton, pos=click_point)
        QCoreApplication.processEvents()
        assert (second_row.x(), second_row.y()) == original_position
        QTest.mouseRelease(root, Qt.MouseButton.LeftButton, pos=click_point)
        QCoreApplication.processEvents()
        assert (second_row.x(), second_row.y()) == original_position
        assert view_model.selected["id"] == second_row.property("itemId")
        view_model.setCatalogQuery("图片-299")
        assert gallery_model.rowCount() == 1
        view_model.setCatalogQuery("")
        assert gallery_model.rowCount() == 300
        view_model.setGalleryDensity("compact")
        QCoreApplication.processEvents()
        assert config_repository.current.ui.content_gallery_density == "compact"
        assert catalog_grid.property("columns") >= initial_columns
        view_model.setGalleryDensity("comfortable")
        assert catalog_grid.property("contentWidth") <= catalog_grid.property("width") + 1
        root.setProperty("width", 1280)
        root.setProperty("height", 720)
        QCoreApplication.processEvents()
        narrow_columns = catalog_grid.property("columns")
        root.setProperty("width", 2560)
        root.setProperty("height", 1440)
        QCoreApplication.processEvents()
        assert catalog_grid.property("columns") > narrow_columns
        catalog_grid.setProperty("contentY", 1200)
        QCoreApplication.processEvents()
        forbidden = ("ReferenceError", "Cannot create delegate", "Binding loop", "TypeError")
        assert not [message for message in qml_messages if any(x in message for x in forbidden)]
        root_id = view_model.watchRoots[0]["id"]
        view_model.setWatchRootEnabled(root_id, False)
        assert view_model.watchRoots[0]["enabled"] is False
        view_model.removeWatchRoot(root_id)
        assert view_model.catalogMode == "demo"
    finally:
        qInstallMessageHandler(previous_handler)
        for root_object in engine.rootObjects():
            root_object.close()
        view_model.shutdown()
        runtime.engine.dispose()
