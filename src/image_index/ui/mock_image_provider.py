# pyright: reportIncompatibleMethodOverride=false
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtQuick import QQuickImageProvider


class MockImageProvider(QQuickImageProvider):
    """Creates a small deterministic project-owned thumbnail set."""

    def __init__(self) -> None:
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(
        self,
        image_id: str,
        size: QSize,
        requested_size: QSize,
    ) -> QImage:
        index = int(image_id.split("/")[0]) % 24
        width = requested_size.width() if requested_size.width() > 0 else 240
        height = requested_size.height() if requested_size.height() > 0 else 150
        image = QImage(width, height, QImage.Format.Format_RGB32)
        paper = QColor("#f0eadb")
        ink = QColor("#11100e")
        accents = [QColor("#9d3d31"), QColor("#315f64"), QColor("#6c6540"), ink]
        accent = accents[index % len(accents)]
        image.fill(paper)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setPen(QPen(ink, max(1, width // 120)))
        cell = max(6, min(width, height) // (8 + index % 4))

        if index % 4 == 0:
            for x in range(-height, width, cell * 2):
                painter.fillRect(x, 0, cell, height, accent)
                painter.fillRect(x + cell, height // 2, cell, height // 2, ink)
        elif index % 4 == 1:
            painter.fillRect(0, height * 2 // 3, width, height // 3, ink)
            for x in range(cell, width, cell * 3):
                tower = (x // cell + index) % 5 + 2
                painter.fillRect(x, height * 2 // 3 - tower * cell, cell * 2, tower * cell, accent)
                for y in range(height * 2 // 3 - tower * cell + cell, height * 2 // 3, cell * 2):
                    painter.fillRect(x + cell // 2, y, max(1, cell // 3), max(1, cell // 3), paper)
        elif index % 4 == 2:
            for ring in range(6, 0, -1):
                color = accent if ring % 2 else paper
                radius = ring * min(width, height) // 14
                painter.setBrush(color)
                painter.drawEllipse(
                    width // 2 - radius,
                    height // 2 - radius,
                    radius * 2,
                    radius * 2,
                )
            painter.drawLine(0, height // 2, width, height // 2)
        else:
            for y in range(0, height, cell):
                for x in range(0, width, cell):
                    if (x // cell + y // cell + index) % 3 == 0:
                        painter.fillRect(x, y, cell, cell, accent)
            painter.setPen(QPen(ink, max(2, cell // 3)))
            painter.drawLine(0, height, width, 0)
            painter.drawLine(0, 0, width, height)

        painter.setPen(QPen(ink, 1, Qt.PenStyle.SolidLine))
        painter.drawRect(0, 0, width - 1, height - 1)
        painter.end()
        size.setWidth(width)
        size.setHeight(height)
        return image
