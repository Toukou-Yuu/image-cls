# pyright: reportIncompatibleMethodOverride=false
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtQuick import QQuickImageProvider

_BLACK = QColor("#000000")
_WHITE = QColor("#ffffff")
_BAYER_4X4 = (
    (0, 8, 2, 10),
    (12, 4, 14, 6),
    (3, 11, 1, 9),
    (15, 7, 13, 5),
)


class MockImageProvider(QQuickImageProvider):
    """Build deterministic scene-like thumbnails and quantize them to true 1-bit."""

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
        # Render on a compact deterministic raster. Scaling is deliberately nearest-neighbour.
        source_width = max(120, min(320, width))
        source_height = max(80, min(200, height))
        grayscale = self._draw_scene(index, source_width, source_height)
        binary = self._ordered_dither(grayscale, index)
        if binary.size() != QSize(width, height):
            binary = binary.scaled(
                width,
                height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.FastTransformation,
            )
        size.setWidth(width)
        size.setHeight(height)
        return binary

    @staticmethod
    def _draw_scene(index: int, width: int, height: int) -> QImage:
        image = QImage(width, height, QImage.Format.Format_RGB32)
        image.fill(QColor(236, 236, 236))
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        variant = index // 6
        kind = index % 6

        if kind == 0:
            MockImageProvider._draw_city(painter, width, height, variant)
        elif kind == 1:
            MockImageProvider._draw_portrait(painter, width, height, variant)
        elif kind == 2:
            MockImageProvider._draw_landscape(painter, width, height, variant)
        elif kind == 3:
            MockImageProvider._draw_graphic(painter, width, height, variant)
        elif kind == 4:
            MockImageProvider._draw_interior(painter, width, height, variant)
        else:
            MockImageProvider._draw_machine(painter, width, height, variant)

        painter.setPen(QPen(QColor(24, 24, 24), 1))
        painter.drawRect(0, 0, width - 1, height - 1)
        painter.end()
        return image

    @staticmethod
    def _draw_city(painter: QPainter, width: int, height: int, variant: int) -> None:
        horizon = height * 2 // 3
        painter.fillRect(0, horizon, width, height - horizon, QColor(76, 76, 76))
        x = 4
        while x < width:
            building_width = 10 + ((x + variant * 7) % 20)
            building_height = 28 + ((x * 3 + variant * 17) % max(30, height // 2))
            shade = 32 + ((x + variant * 23) % 95)
            painter.fillRect(
                x,
                horizon - building_height,
                building_width,
                building_height,
                QColor(shade, shade, shade),
            )
            for window_y in range(horizon - building_height + 5, horizon - 3, 9):
                painter.fillRect(x + 3, window_y, 2, 3, QColor(220, 220, 220))
                painter.fillRect(x + 8, window_y, 2, 3, QColor(180, 180, 180))
            x += building_width + 3
        painter.setPen(QPen(QColor(36, 36, 36), 1))
        for rain_x in range((variant * 5) % 11, width, 11):
            painter.drawLine(rain_x, 0, rain_x - 8, horizon)
        for reflection_x in range(8, width, 17):
            painter.drawLine(reflection_x, horizon + 4, reflection_x - 6, height - 3)

    @staticmethod
    def _draw_portrait(painter: QPainter, width: int, height: int, variant: int) -> None:
        cx = width // 2 + (variant - 1) * width // 15
        head_width = width // 3
        head_height = height // 2
        head_left = cx - head_width // 2
        head_top = height // 6
        painter.fillRect(head_left, head_top, head_width, head_height, QColor(196, 196, 196))
        hair = QColor(38 + variant * 12, 38 + variant * 12, 38 + variant * 12)
        painter.fillRect(head_left - 6, head_top - 8, head_width + 12, head_height // 3, hair)
        for lock in range(0, head_width + 8, 8):
            lock_height = 12 + (lock * 3 + variant * 5) % 25
            painter.fillRect(
                head_left - 4 + lock, head_top + head_height // 4, 5, lock_height, hair
            )
        painter.setPen(QPen(QColor(28, 28, 28), 2))
        painter.drawRect(head_left, head_top, head_width, head_height)
        eye_y = head_top + head_height * 3 // 5
        painter.fillRect(cx - 12, eye_y, 4, 3, QColor(20, 20, 20))
        painter.fillRect(cx + 8, eye_y, 4, 3, QColor(20, 20, 20))
        painter.drawLine(cx - 5, eye_y + 13, cx + 7, eye_y + 13)
        shoulder_top = head_top + head_height - 3
        painter.fillRect(
            cx - width // 4,
            shoulder_top,
            width // 2,
            height - shoulder_top,
            QColor(66, 66, 66),
        )

    @staticmethod
    def _draw_landscape(painter: QPainter, width: int, height: int, variant: int) -> None:
        painter.fillRect(0, 0, width, height // 2, QColor(216, 216, 216))
        mountain = QColor(112 + variant * 8, 112 + variant * 8, 112 + variant * 8)
        for x in range(width):
            first_peak = abs(x - width // 3) * 7 // 10 + height // 5
            second_peak = abs(x - width * 3 // 4) // 2 + height // 4
            top = min(first_peak, second_peak, height * 3 // 5)
            painter.fillRect(x, top, 1, height * 3 // 5 - top, mountain)
        painter.fillRect(0, height * 3 // 5, width, height * 2 // 5, QColor(172, 172, 172))
        painter.setPen(QPen(QColor(42, 42, 42), 1))
        for x in range(5 + variant * 3, width, 13):
            base = height * 4 // 5
            painter.drawLine(x, base, x, base - 22)
            painter.drawLine(x, base - 18, x - 6, base - 8)
            painter.drawLine(x, base - 18, x + 6, base - 8)
        for y in range(height * 4 // 5, height, 6):
            painter.drawLine(0, y, width, y)

    @staticmethod
    def _draw_graphic(painter: QPainter, width: int, height: int, variant: int) -> None:
        painter.fillRect(0, 0, width, height, QColor(232, 232, 232))
        painter.fillRect(8, 8, width // 3, height - 16, QColor(30, 30, 30))
        painter.fillRect(
            width // 3, height // 3, width * 2 // 3 - 8, height // 4, QColor(92, 92, 92)
        )
        painter.setPen(QPen(QColor(24, 24, 24), 2))
        radius = min(width, height) // 4
        for inset in range(0, radius, 6):
            shade = 182 if (inset // 6) % 2 == 0 else 238
            painter.fillRect(
                width * 2 // 3 - radius + inset,
                height // 2 - radius + inset,
                radius * 2 - inset * 2,
                radius * 2 - inset * 2,
                QColor(shade, shade, shade),
            )
        painter.drawRect(width * 2 // 3 - radius, height // 2 - radius, radius * 2, radius * 2)
        painter.setPen(QPen(QColor(26, 26, 26), 2 + variant))
        painter.drawLine(width // 3, height - 8, width - 8, 8)
        painter.setPen(QPen(QColor(242, 242, 242), 1))
        for y in range(18, height - 8, 12):
            painter.drawLine(14, y, width // 3 - 8, y)

    @staticmethod
    def _draw_interior(painter: QPainter, width: int, height: int, variant: int) -> None:
        center = QPoint(width // 2, height // 2)
        painter.fillRect(0, 0, width, height, QColor(202, 202, 202))
        painter.setPen(QPen(QColor(38, 38, 38), 2))
        for corner in (QPoint(0, 0), QPoint(width, 0), QPoint(0, height), QPoint(width, height)):
            painter.drawLine(corner, center)
        window = QRect(width // 3, height // 5, width // 3, height // 3)
        painter.fillRect(window, QColor(238, 238, 238))
        painter.drawRect(window)
        painter.drawLine(window.center().x(), window.top(), window.center().x(), window.bottom())
        painter.drawLine(window.left(), window.center().y(), window.right(), window.center().y())
        painter.fillRect(
            12 + variant * 5, height * 2 // 3, width // 3, height // 5, QColor(70, 70, 70)
        )
        for x in range(0, width, 12):
            painter.drawLine(center.x(), center.y(), x, height)

    @staticmethod
    def _draw_machine(painter: QPainter, width: int, height: int, variant: int) -> None:
        painter.fillRect(0, 0, width, height, QColor(186, 186, 186))
        painter.setPen(QPen(QColor(28, 28, 28), 2))
        for ring, offset in ((min(width, height) // 3, 0), (min(width, height) // 5, 1)):
            cx = width // 2 + offset * width // 5
            cy = height // 2 - offset * height // 6
            painter.fillRect(cx - ring, cy - ring, ring * 2, ring * 2, QColor(100, 100, 100))
            painter.drawRect(cx - ring, cy - ring, ring * 2, ring * 2)
            painter.fillRect(
                cx - ring // 3,
                cy - ring // 3,
                ring * 2 // 3,
                ring * 2 // 3,
                QColor(220, 220, 220),
            )
        painter.setPen(QPen(QColor(35, 35, 35), 3))
        for x in range(4 + variant, width, 17):
            painter.drawLine(x, 0, width - x, height)
        painter.setPen(QPen(QColor(238, 238, 238), 1))
        for y in range(6, height, 9):
            painter.drawLine(0, y, width, y)

    @staticmethod
    def _ordered_dither(grayscale: QImage, phase: int) -> QImage:
        width = grayscale.width()
        height = grayscale.height()
        binary = QImage(width, height, QImage.Format.Format_RGB32)
        for y in range(height):
            matrix_y = (y + phase) % 4
            for x in range(width):
                level = grayscale.pixelColor(x, y).lightness()
                threshold = (_BAYER_4X4[matrix_y][(x + phase) % 4] + 0.5) * 16
                binary.setPixelColor(x, y, _WHITE if level >= threshold else _BLACK)
        return binary
