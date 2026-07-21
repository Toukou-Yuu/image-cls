# pyright: reportIncompatibleMethodOverride=false
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtQml import QQmlImageProviderBase
from PySide6.QtQuick import QQuickImageProvider


class CachedThumbnailProvider(QQuickImageProvider):
    def __init__(self, cache_root: Path) -> None:
        super().__init__(
            QQuickImageProvider.ImageType.Image,
            QQmlImageProviderBase.Flag.ForceAsynchronousImageLoading,
        )
        self._cache_root = cache_root.resolve()

    def _placeholder(self, width: int, height: int) -> QImage:
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(QColor("#ffffff"))
        painter = QPainter(image)
        painter.setPen(QPen(QColor("#000000"), 2))
        painter.drawRect(1, 1, width - 3, height - 3)
        painter.drawLine(0, 0, width, height)
        painter.drawLine(0, height, width, 0)
        painter.end()
        return image

    def requestImage(
        self,
        image_id: str,
        size: QSize,
        requested_size: QSize,
    ) -> QImage:
        relative = image_id.split("?", 1)[0].replace("\\", "/").lstrip("/")
        target = (self._cache_root / relative).resolve()
        width = requested_size.width() if requested_size.width() > 0 else 256
        height = requested_size.height() if requested_size.height() > 0 else 256
        if self._cache_root not in target.parents or not target.is_file():
            image = self._placeholder(width, height)
        else:
            image = QImage(str(target))
            if image.isNull():
                image = self._placeholder(width, height)
            elif requested_size.isValid():
                image = image.scaled(
                    requested_size,
                    aspectMode=Qt.AspectRatioMode.KeepAspectRatio,
                    mode=Qt.TransformationMode.SmoothTransformation,
                )
        size.setWidth(image.width())
        size.setHeight(image.height())
        return image
