from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from PySide6.QtCore import (
    QCoreApplication,
    QMetaObject,
    QObject,
    QPointF,
    Qt,
    QUrl,
    qInstallMessageHandler,
)
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from image_index.application.worker_protocol import WorkSubmissionStatus
from image_index.bootstrap import _load_fonts
from image_index.domain.models import SystemStatus
from image_index.infrastructure.config import ConfigFileRepository
from image_index.infrastructure.database import SqlAlchemyJobRepository, initialize_database
from image_index.ui.models import GalleryListModel, ReviewListModel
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
    view_model = AppViewModel(
        config_repository=config_repository,
        job_repository=job_repository,
        worker=worker,
        metrics=FixedMetrics(),
        config_path=config_repository.runtime_path,
        directory_picker=StaticDirectoryPicker(library),
    )
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("appViewModel", view_model)
    engine.load(QUrl.fromLocalFile(str(project_root / "src/image_index/ui/qml/Main.qml")))
    try:
        assert engine.rootObjects(), qml_messages
        root = engine.rootObjects()[0]
        assert root.objectName() == "mainWindow"
        for page in range(5):
            view_model.switchPage(page)
            assert view_model.currentPage == page
        assert view_model.galleryModel.rowCount() == 0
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
                "imageId": f"image-{index}",
                "title": f"图片-{index:03d}.jpg",
                "subtitle": "等待内容分析",
                "imageUrl": "",
                "group": "等待内容分析",
                "similarity": 0.0,
                "tags": [],
                "summary": "",
                "absolutePath": str(library / f"图片-{index:03d}.jpg"),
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
        settings_page = root.findChild(QObject, "settingsPage")
        save_settings = root.findChild(QObject, "saveSettingsButton")
        vision_model = root.findChild(QObject, "visionModelField")
        embedding_model = root.findChild(QObject, "embeddingModelField")
        prompt_scroll_view = root.findChild(QObject, "contentPromptScrollView")
        prompt_editor = root.findChild(QObject, "contentPromptEditor")
        save_prompt = root.findChild(QObject, "savePromptButton")
        confirm_prompt = root.findChild(QObject, "confirmPromptSave")
        confirm_save_prompt = root.findChild(QObject, "confirmSavePromptButton")
        cancel_prompt = root.findChild(QObject, "cancelPromptSaveButton")
        warning_text = root.findChild(QObject, "promptSaveWarningText")
        assert all(
            item is not None
            for item in (
                settings_page,
                save_settings,
                vision_model,
                embedding_model,
                prompt_scroll_view,
                prompt_editor,
                save_prompt,
                confirm_prompt,
                confirm_save_prompt,
                cancel_prompt,
                warning_text,
            )
        )
        assert vision_model.property("text") == view_model.visionModel
        assert embedding_model.property("text") == view_model.embeddingModel
        vision_model.setProperty("text", "vision-model-v2")
        embedding_model.setProperty("text", "embedding-model-v2")
        assert QMetaObject.invokeMethod(save_settings, "click")
        QCoreApplication.processEvents()
        assert config_repository.current.providers.vision.profiles["local_qwen"].model == (
            "vision-model-v2"
        )
        assert config_repository.current.providers.embedding.profiles[
            "local_qwen_vl"
        ].model == "embedding-model-v2"
        view_model._ingestion_status_cache["uniqueImages"] = 280
        view_model.ingestionStatusChanged.emit()
        view_model.switchPage(4)
        settings_page.setProperty("activeTab", 2)
        QCoreApplication.processEvents()
        prompt_flickable = prompt_scroll_view.property("contentItem")
        assert isinstance(prompt_flickable, QQuickItem)
        assert prompt_flickable.property("contentHeight") > prompt_flickable.property("height")
        prompt_flickable.setProperty("contentY", 120)
        QCoreApplication.processEvents()
        assert prompt_flickable.property("contentY") == pytest.approx(120)
        candidate_prompt = view_model.contentPrompt + "\n补充一条用于 UI 测试的内容分析规则。"
        prompt_editor.setProperty("text", candidate_prompt)
        QCoreApplication.processEvents()
        assert save_prompt.property("enabled") is True
        assert QMetaObject.invokeMethod(save_prompt, "click")
        QCoreApplication.processEvents()
        assert confirm_prompt.property("visible") is True
        assert "280 张图片" in warning_text.property("text")
        assert config_repository.current.content_analysis.prompt != candidate_prompt
        assert QMetaObject.invokeMethod(cancel_prompt, "click")
        assert confirm_prompt.property("visible") is False
        assert QMetaObject.invokeMethod(save_prompt, "click")
        assert QMetaObject.invokeMethod(confirm_save_prompt, "click")
        QCoreApplication.processEvents()
        assert config_repository.current.content_analysis.prompt == candidate_prompt
        assert confirm_prompt.property("visible") is False
        assert save_prompt.property("enabled") is False
        view_model.switchPage(0)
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

        content_page = root.findChild(QObject, "contentPage")
        theme_inspector = root.findChild(QObject, "themeInspectorPanel")
        similarity_panel = root.findChild(QObject, "similarityPanel")
        similarity_list = root.findChild(QObject, "similarityResultList")
        assert isinstance(theme_inspector, QObject)
        assert isinstance(similarity_panel, QObject)
        description_section = theme_inspector.findChild(
            QObject, "inspectorDescriptionSection"
        )
        tags_section = theme_inspector.findChild(QObject, "inspectorTagsSection")
        theme_scroll = theme_inspector.findChild(QObject, "inspectorScrollView")
        assert all(
            item is not None
            for item in (
                content_page,
                theme_inspector,
                similarity_panel,
                similarity_list,
                description_section,
                tags_section,
                theme_scroll,
            )
        )
        assert content_page.property("wideInspectors") is True
        assert theme_inspector.property("visible") is True
        assert similarity_panel.property("visible") is True

        view_model._selected = {
            **catalog_records[0],
            "summary": "很长的场景描述。" * 120,
            "tags": [f"多行标签-{index:02d}" for index in range(30)]
            + ["不会横向溢出的超长标签" * 20],
        }
        view_model.selectedChanged.emit()
        root.setProperty("height", 720)
        QCoreApplication.processEvents()
        assert description_section.property("height") > 94
        assert tags_section.property("height") > 112
        theme_flickable = theme_scroll.property("contentItem")
        assert isinstance(theme_flickable, QQuickItem)
        assert theme_flickable.property("contentHeight") > theme_flickable.property("height")
        theme_flickable.setProperty("contentY", 100)
        assert theme_flickable.property("contentY") == pytest.approx(100)

        search_records = [
            {**catalog_records[index], "similarity": 1.0 - index / 100}
            for index in range(50)
        ]
        view_model._search_records = search_records
        view_model._search_model.replace_records(search_records)
        view_model._search_status = "READY"
        view_model.searchChanged.emit()
        QCoreApplication.processEvents()
        assert view_model.searchResultCount == 50
        assert view_model.searchTopSimilarity == pytest.approx(1.0)
        assert similarity_list.property("count") == 50
        assert similarity_list.property("contentHeight") > similarity_list.property("height")
        assert catalog_grid.property("count") == 300

        root.setProperty("width", 1280)
        QCoreApplication.processEvents()
        assert content_page.property("wideInspectors") is False
        view_model.searchChanged.emit()
        QCoreApplication.processEvents()
        assert theme_inspector.property("visible") is False
        assert similarity_panel.property("visible") is True
        similarity_list.setProperty("currentIndex", 0)
        QCoreApplication.processEvents()
        first_result = similarity_list.property("currentItem")
        assert isinstance(first_result, QQuickItem)
        click_result = first_result.mapToScene(
            QPointF(first_result.width() / 2, first_result.height() / 2)
        ).toPoint()
        QTest.mouseClick(root, Qt.MouseButton.LeftButton, pos=click_result)
        QCoreApplication.processEvents()
        assert view_model.selected["id"] == search_records[0]["id"]
        assert theme_inspector.property("visible") is True
        assert similarity_panel.property("visible") is False
        root.setProperty("width", 1680)
        root.setProperty("height", 960)
        QCoreApplication.processEvents()

        review_model = view_model.reviewModel
        assert isinstance(review_model, ReviewListModel)
        review_model.sync_records(
            [
                {
                    "id": f"job-{index}",
                    "title": f"内容分析 // {index:08d}",
                    "taskType": "content_analysis",
                    "state": "COMPLETED",
                    "progress": 100,
                    "error": "状态流正常",
                    "retryable": False,
                }
                for index in range(20)
            ]
        )
        review_loader = root.findChild(QObject, "reviewPageLoader")
        assert review_loader is not None
        view_model.switchPage(3)
        QCoreApplication.processEvents()
        QTest.qWait(50)
        review_page = review_loader.property("item")
        assert isinstance(review_page, QQuickItem)
        review_list = review_page.findChild(QObject, "reviewJobList")
        assert review_list is not None
        assert review_list.property("count") == 20
        assert len(_visual_items(review_page)) < 1000
        view_model.switchPage(0)
        QCoreApplication.processEvents()
        assert review_loader.property("item") is None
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
        forbidden = (
            "ReferenceError",
            "Cannot create delegate",
            "Binding loop",
            "TypeError",
            "ScrollBar attached property must be attached",
            "Cannot assign to non-existent property",
            "Unable to assign",
        )
        assert not [message for message in qml_messages if any(x in message for x in forbidden)]
        root_id = view_model.watchRoots[0]["id"]
        view_model.setWatchRootEnabled(root_id, False)
        assert view_model.watchRoots[0]["enabled"] is False
        view_model.removeWatchRoot(root_id)
        assert view_model.catalogMode == "empty"
    finally:
        qInstallMessageHandler(previous_handler)
        for root_object in engine.rootObjects():
            root_object.close()
        view_model.shutdown()
        runtime.engine.dispose()
