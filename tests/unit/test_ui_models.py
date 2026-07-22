from __future__ import annotations

from PySide6.QtTest import QSignalSpy

from image_index.ui.models import GalleryListModel, ReviewListModel


def _record(item_id: str, title: str) -> dict[str, object]:
    return {
        "id": item_id,
        "imageId": f"image-{item_id}",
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


def test_feature_commit_updates_only_matching_image_roles(qapp: object) -> None:
    model = GalleryListModel([_record("one", "一"), _record("two", "二")])
    changes = QSignalSpy(model.dataChanged)

    changed = model.update_by_image_id(
        "image-two",
        {"subtitle": "新场景", "group": "新主题"},
        [model.SubtitleRole, model.GroupRole],
    )

    assert changed == 1
    assert changes.count() == 1
    top_left, bottom_right, roles = changes.at(0)
    assert top_left.row() == bottom_right.row() == 1
    assert roles == [model.SubtitleRole, model.GroupRole]


def _review_record(item_id: str, *, state: str = "DISCOVERED") -> dict[str, object]:
    return {
        "id": item_id,
        "title": f"任务 {item_id}",
        "taskType": "content_analysis",
        "state": state,
        "progress": 0,
        "error": "状态流正常",
        "retryable": False,
    }


def test_review_update_changes_only_the_affected_row(qapp: object) -> None:
    model = ReviewListModel([_review_record("one"), _review_record("two")])
    resets = QSignalSpy(model.modelReset)
    changes = QSignalSpy(model.dataChanged)

    model.sync_records(
        [_review_record("one"), _review_record("two", state="ANNOTATING")]
    )

    assert resets.count() == 0
    assert changes.count() == 1
    top_left, bottom_right, roles = changes.at(0)
    assert top_left.row() == bottom_right.row() == 1
    assert roles == [model.StateRole]


def test_review_rolling_window_uses_row_operations(qapp: object) -> None:
    model = ReviewListModel(
        [_review_record("two"), _review_record("one"), _review_record("expired")]
    )
    resets = QSignalSpy(model.modelReset)
    inserts = QSignalSpy(model.rowsInserted)
    removes = QSignalSpy(model.rowsRemoved)

    model.sync_records(
        [_review_record("three"), _review_record("two"), _review_record("one")]
    )

    assert resets.count() == 0
    assert inserts.count() == 1
    assert removes.count() == 1
    assert model.data(model.index(0, 0), model.JobIdRole) == "three"
