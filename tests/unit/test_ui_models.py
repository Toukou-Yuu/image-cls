from __future__ import annotations

from PySide6.QtTest import QSignalSpy

from image_index.ui.models import GalleryListModel


def _record(item_id: str, title: str) -> dict[str, object]:
    return {
        "id": item_id,
        "title": title,
        "subtitle": "等待内容分析",
        "imageUrl": "image://mock/0",
        "group": "等待内容分析",
        "similarity": 0.0,
    }


def test_catalog_append_does_not_reset_model(qapp: object) -> None:
    model = GalleryListModel([_record("one", "一")])
    resets = QSignalSpy(model.modelReset)
    inserts = QSignalSpy(model.rowsInserted)

    model.sync_records([_record("one", "一"), _record("two", "二")])

    assert model.rowCount() == 2
    assert resets.count() == 0
    assert inserts.count() == 1


def test_catalog_update_with_stable_ids_preserves_rows(qapp: object) -> None:
    model = GalleryListModel([_record("one", "旧标题")])
    resets = QSignalSpy(model.modelReset)
    changes = QSignalSpy(model.dataChanged)

    model.sync_records([_record("one", "新标题")])

    assert resets.count() == 0
    assert changes.count() == 1
    assert model.data(model.index(0, 0), model.TitleRole) == "新标题"
