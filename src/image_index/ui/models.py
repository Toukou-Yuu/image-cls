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
