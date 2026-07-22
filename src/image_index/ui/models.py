from __future__ import annotations

from typing import Any, ClassVar

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QPersistentModelIndex,
    Qt,
)

_INVALID_INDEX = QModelIndex()


class GalleryListModel(QAbstractListModel):
    IdRole = Qt.ItemDataRole.UserRole + 1
    TitleRole = IdRole + 1
    SubtitleRole = IdRole + 2
    ImageRole = IdRole + 3
    GroupRole = IdRole + 4
    SimilarityRole = IdRole + 5

    _ROLE_NAMES: ClassVar[dict[int, QByteArray]] = {
        IdRole: QByteArray(b"itemId"),
        TitleRole: QByteArray(b"title"),
        SubtitleRole: QByteArray(b"subtitle"),
        ImageRole: QByteArray(b"imageUrl"),
        GroupRole: QByteArray(b"groupName"),
        SimilarityRole: QByteArray(b"similarity"),
    }

    def __init__(self, records: list[dict[str, Any]]) -> None:
        super().__init__()
        self._records = records

    def rowCount(
        self,
        parent: QModelIndex | QPersistentModelIndex = _INVALID_INDEX,
    ) -> int:
        return 0 if parent.isValid() else len(self._records)

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._records):
            return None
        record = self._records[index.row()]
        role_keys = {
            self.IdRole: "id",
            self.TitleRole: "title",
            self.SubtitleRole: "subtitle",
            self.ImageRole: "imageUrl",
            self.GroupRole: "group",
            self.SimilarityRole: "similarity",
        }
        key = role_keys.get(role)
        return None if key is None else record[key]

    def roleNames(self) -> dict[int, QByteArray]:
        return self._ROLE_NAMES

    def replace_records(self, records: list[dict[str, Any]]) -> None:
        self.beginResetModel()
        self._records = records
        self.endResetModel()

    def sync_records(self, records: list[dict[str, Any]]) -> None:
        old_ids = [str(record["id"]) for record in self._records]
        new_ids = [str(record["id"]) for record in records]
        if old_ids == new_ids:
            self._records = records
            if records:
                self.dataChanged.emit(
                    self.index(0, 0),
                    self.index(len(records) - 1, 0),
                    list(self._ROLE_NAMES),
                )
            return
        if len(new_ids) >= len(old_ids) and new_ids[: len(old_ids)] == old_ids:
            first = len(old_ids)
            last = len(new_ids) - 1
            self._records = records[:first]
            if first <= last:
                self.beginInsertRows(_INVALID_INDEX, first, last)
                self._records.extend(records[first:])
                self.endInsertRows()
            return
        self.replace_records(records)

    def update_by_image_id(self, image_id: str, updates: dict[str, Any], roles: list[int]) -> int:
        changed = 0
        for row, record in enumerate(self._records):
            if record.get("imageId") != image_id:
                continue
            record.update(updates)
            index = self.index(row, 0)
            self.dataChanged.emit(index, index, roles)
            changed += 1
        return changed


class ReviewListModel(QAbstractListModel):
    JobIdRole = Qt.ItemDataRole.UserRole + 1
    TitleRole = JobIdRole + 1
    TaskTypeRole = JobIdRole + 2
    StateRole = JobIdRole + 3
    ProgressRole = JobIdRole + 4
    ErrorRole = JobIdRole + 5
    RetryableRole = JobIdRole + 6

    _ROLE_FIELDS: ClassVar[dict[int, str]] = {
        JobIdRole: "id",
        TitleRole: "title",
        TaskTypeRole: "taskType",
        StateRole: "state",
        ProgressRole: "progress",
        ErrorRole: "error",
        RetryableRole: "retryable",
    }
    _ROLE_NAMES: ClassVar[dict[int, QByteArray]] = {
        JobIdRole: QByteArray(b"jobId"),
        TitleRole: QByteArray(b"title"),
        TaskTypeRole: QByteArray(b"taskType"),
        StateRole: QByteArray(b"state"),
        ProgressRole: QByteArray(b"progress"),
        ErrorRole: QByteArray(b"error"),
        RetryableRole: QByteArray(b"retryable"),
    }

    def __init__(self, records: list[dict[str, Any]] | None = None) -> None:
        super().__init__()
        self._records = [dict(record) for record in records or []]

    def rowCount(
        self,
        parent: QModelIndex | QPersistentModelIndex = _INVALID_INDEX,
    ) -> int:
        return 0 if parent.isValid() else len(self._records)

    def data(
        self,
        index: QModelIndex | QPersistentModelIndex,
        role: int = Qt.ItemDataRole.DisplayRole,
    ) -> Any:
        if not index.isValid() or not 0 <= index.row() < len(self._records):
            return None
        field = self._ROLE_FIELDS.get(role)
        return None if field is None else self._records[index.row()][field]

    def roleNames(self) -> dict[int, QByteArray]:
        return self._ROLE_NAMES

    def sync_records(self, records: list[dict[str, Any]]) -> None:
        incoming = [dict(record) for record in records]
        incoming_ids = [str(record["id"]) for record in incoming]
        if len(set(incoming_ids)) != len(incoming_ids):
            raise ValueError("review records must have unique IDs")

        incoming_id_set = set(incoming_ids)
        for row in range(len(self._records) - 1, -1, -1):
            if str(self._records[row]["id"]) in incoming_id_set:
                continue
            self.beginRemoveRows(_INVALID_INDEX, row, row)
            self._records.pop(row)
            self.endRemoveRows()

        for target_row, record in enumerate(incoming):
            target_id = str(record["id"])
            if (
                target_row < len(self._records)
                and str(self._records[target_row]["id"]) == target_id
            ):
                continue
            source_row = next(
                (
                    row
                    for row in range(target_row + 1, len(self._records))
                    if str(self._records[row]["id"]) == target_id
                ),
                None,
            )
            if source_row is None:
                self.beginInsertRows(_INVALID_INDEX, target_row, target_row)
                self._records.insert(target_row, record)
                self.endInsertRows()
                continue
            self.beginMoveRows(
                _INVALID_INDEX,
                source_row,
                source_row,
                _INVALID_INDEX,
                target_row,
            )
            moved = self._records.pop(source_row)
            self._records.insert(target_row, moved)
            self.endMoveRows()

        for row, record in enumerate(incoming):
            current = self._records[row]
            changed_roles = [
                role
                for role, field in self._ROLE_FIELDS.items()
                if current.get(field) != record.get(field)
            ]
            if not changed_roles:
                continue
            self._records[row] = record
            index = self.index(row, 0)
            self.dataChanged.emit(index, index, changed_roles)
