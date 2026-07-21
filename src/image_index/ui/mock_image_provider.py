# pyright: reportIncompatibleMethodOverride=false
from __future__ import annotations

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPen
from PySide6.QtQuick import QQuickImageProvider


class MockImageProvider(QQuickImageProvider):
    """Build deterministic, full-colour thumbnails without styling the image content."""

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
        source_width = max(160, min(480, width))
        source_height = max(100, min(300, height))
        image = self._draw_scene(index, source_width, source_height)
        if image.size() != QSize(width, height):
            image = image.scaled(
                width,
                height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        size.setWidth(width)
        size.setHeight(height)
        return image

    @staticmethod
    def _draw_scene(index: int, width: int, height: int) -> QImage:
        image = QImage(width, height, QImage.Format.Format_RGB32)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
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
        painter.end()
        return image

    @staticmethod
    def _gradient(
        start: QColor,
        end: QColor,
        height: int,
    ) -> QLinearGradient:
        gradient = QLinearGradient(0, 0, 0, height)
        gradient.setColorAt(0, start)
        gradient.setColorAt(1, end)
        return gradient

    @staticmethod
    def _draw_city(painter: QPainter, width: int, height: int, variant: int) -> None:
        skies = [
            (QColor("#182848"), QColor("#4b6cb7")),
            (QColor("#301860"), QColor("#bc4e9c")),
            (QColor("#0f2027"), QColor("#2c5364")),
            (QColor("#232526"), QColor("#6a7b8c")),
        ]
        start, end = skies[variant]
        painter.fillRect(0, 0, width, height, MockImageProvider._gradient(start, end, height))
        horizon = height * 2 // 3
        road = MockImageProvider._gradient(QColor("#30343b"), QColor("#111318"), height)
        painter.fillRect(0, horizon, width, height - horizon, road)
        x = 3
        accents = [QColor("#ffd166"), QColor("#ff5ca8"), QColor("#70e1f5")]
        while x < width:
            building_width = 11 + ((x + variant * 7) % 22)
            building_height = 28 + ((x * 3 + variant * 17) % max(30, height // 2))
            shade = 18 + ((x + variant * 23) % 38)
            painter.fillRect(
                x,
                horizon - building_height,
                building_width,
                building_height,
                QColor(shade, shade + 5, shade + 14),
            )
            window = accents[(x // 11 + variant) % len(accents)]
            for window_y in range(horizon - building_height + 5, horizon - 3, 9):
                painter.fillRect(x + 3, window_y, 2, 3, window)
                painter.fillRect(x + 8, window_y, 2, 3, window.darker(125))
            x += building_width + 3
        painter.setPen(QPen(QColor(190, 225, 255, 95), 1))
        for rain_x in range((variant * 5) % 11, width, 11):
            painter.drawLine(rain_x, 0, rain_x - 8, horizon)
        painter.setPen(QPen(QColor(120, 205, 255, 130), 2))
        for reflection_x in range(8, width, 17):
            painter.drawLine(reflection_x, horizon + 4, reflection_x - 6, height - 3)

    @staticmethod
    def _draw_portrait(painter: QPainter, width: int, height: int, variant: int) -> None:
        backgrounds = ["#e9c7d7", "#b8d8e8", "#d7d0ef", "#f2cf9f"]
        hair_colours = ["#272331", "#68433d", "#273d57", "#63365e"]
        painter.fillRect(0, 0, width, height, QColor(backgrounds[variant]))
        painter.fillRect(0, height * 3 // 4, width, height // 4, QColor("#8f9db0"))
        cx = width // 2 + (variant - 1) * width // 18
        head_width = width // 3
        head_height = height // 2
        head_left = cx - head_width // 2
        head_top = height // 7
        skin = QColor("#f1c7ab")
        hair = QColor(hair_colours[variant])
        painter.setPen(QPen(hair.darker(130), 2))
        painter.setBrush(skin)
        painter.drawRoundedRect(head_left, head_top, head_width, head_height, 18, 18)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(hair)
        painter.drawRoundedRect(
            head_left - 7,
            head_top - 9,
            head_width + 14,
            head_height // 3,
            16,
            16,
        )
        for lock in range(0, head_width + 8, 8):
            lock_height = 12 + (lock * 3 + variant * 5) % 25
            painter.drawRoundedRect(
                head_left - 4 + lock,
                head_top + head_height // 4,
                6,
                lock_height,
                3,
                3,
            )
        eye_y = head_top + head_height * 3 // 5
        eye = QColor("#342c3b")
        painter.fillRect(cx - 13, eye_y, 5, 3, eye)
        painter.fillRect(cx + 8, eye_y, 5, 3, eye)
        painter.setPen(QPen(QColor("#b16c70"), 2))
        painter.drawLine(cx - 5, eye_y + 14, cx + 7, eye_y + 14)
        shoulder_top = head_top + head_height - 2
        clothes = ["#345995", "#8c4b66", "#445f55", "#735d78"][variant]
        painter.fillRect(cx - width // 4, shoulder_top, width // 2, height, QColor(clothes))

    @staticmethod
    def _draw_landscape(painter: QPainter, width: int, height: int, variant: int) -> None:
        skies = [
            (QColor("#79b7e8"), QColor("#d9ecf6")),
            (QColor("#f6ad72"), QColor("#f9dfb5")),
            (QColor("#8ab6a8"), QColor("#dce8cf")),
            (QColor("#9a8fc2"), QColor("#edd9dd")),
        ]
        start, end = skies[variant]
        painter.fillRect(0, 0, width, height, MockImageProvider._gradient(start, end, height))
        mountain = ["#536b78", "#74534c", "#496959", "#5d587a"][variant]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(mountain))
        peaks = [
            QPoint(0, height * 3 // 5),
            QPoint(width // 3, height // 5),
            QPoint(width // 2, height // 2),
            QPoint(width * 3 // 4, height // 4),
            QPoint(width, height * 3 // 5),
        ]
        painter.drawPolygon(peaks)
        water_top = height * 3 // 5
        water = MockImageProvider._gradient(QColor("#6fa0aa"), QColor("#294e5a"), height)
        painter.fillRect(0, water_top, width, height - water_top, water)
        painter.setPen(QPen(QColor(225, 245, 246, 140), 1))
        for y in range(water_top + 5, height, 7):
            painter.drawLine((y * 3) % 24, y, width - ((y * 5) % 31), y)

    @staticmethod
    def _draw_graphic(painter: QPainter, width: int, height: int, variant: int) -> None:
        palettes = [
            ("#f4efe6", "#e63946", "#1d3557"),
            ("#f7e1d7", "#6d597a", "#355070"),
            ("#e9edc9", "#d4a373", "#344e41"),
            ("#edf2f4", "#ef8354", "#2d3142"),
        ]
        background, accent, dark = palettes[variant]
        painter.fillRect(0, 0, width, height, QColor(background))
        painter.fillRect(8, 8, width // 3, height - 16, QColor(dark))
        painter.fillRect(
            width // 3,
            height // 3,
            width * 2 // 3 - 8,
            height // 4,
            QColor(accent),
        )
        radius = min(width, height) // 4
        painter.setBrush(QColor(background))
        painter.setPen(QPen(QColor(dark), 4))
        painter.drawEllipse(
            width * 2 // 3 - radius,
            height // 2 - radius,
            radius * 2,
            radius * 2,
        )
        painter.setPen(QPen(QColor(accent), 3 + variant))
        painter.drawLine(width // 3, height - 8, width - 8, 8)
        painter.setPen(QPen(QColor(background), 2))
        for y in range(18, height - 8, 12):
            painter.drawLine(14, y, width // 3 - 8, y)

    @staticmethod
    def _draw_interior(painter: QPainter, width: int, height: int, variant: int) -> None:
        walls = ["#ddd0c0", "#c8d7df", "#d8d3c7", "#d7c2b0"]
        floors = ["#786557", "#5e7480", "#70685e", "#805c4d"]
        painter.fillRect(0, 0, width, height, QColor(walls[variant]))
        center = QPoint(width // 2, height // 2)
        painter.setPen(QPen(QColor(floors[variant]).darker(135), 2))
        for corner in (QPoint(0, 0), QPoint(width, 0), QPoint(0, height), QPoint(width, height)):
            painter.drawLine(corner, center)
        window = QRect(width // 3, height // 5, width // 3, height // 3)
        painter.fillRect(window, QColor("#a8d8ea"))
        painter.drawRect(window)
        painter.drawLine(window.center().x(), window.top(), window.center().x(), window.bottom())
        painter.drawLine(window.left(), window.center().y(), window.right(), window.center().y())
        painter.fillRect(0, height * 2 // 3, width, height // 3, QColor(floors[variant]))
        sofa = ["#b05c62", "#547b8c", "#738b62", "#a46f55"][variant]
        painter.fillRect(12 + variant * 5, height * 2 // 3, width // 3, height // 5, QColor(sofa))
        painter.setPen(QPen(QColor(floors[variant]).lighter(145), 1))
        for x in range(0, width, 12):
            painter.drawLine(center.x(), center.y(), x, height)

    @staticmethod
    def _draw_machine(painter: QPainter, width: int, height: int, variant: int) -> None:
        backgrounds = ["#6f7780", "#526b71", "#77736b", "#5d6170"]
        accents = ["#e5a742", "#3eb7a7", "#d46b52", "#7b9de3"]
        painter.fillRect(0, 0, width, height, QColor(backgrounds[variant]))
        painter.setPen(QPen(QColor("#252a30"), 3))
        for ring, offset in ((min(width, height) // 3, 0), (min(width, height) // 5, 1)):
            cx = width // 2 + offset * width // 5
            cy = height // 2 - offset * height // 6
            painter.setBrush(QColor(accents[variant]))
            painter.drawEllipse(cx - ring, cy - ring, ring * 2, ring * 2)
            painter.setBrush(QColor("#cbd0d4"))
            painter.drawEllipse(
                cx - ring // 3,
                cy - ring // 3,
                ring * 2 // 3,
                ring * 2 // 3,
            )
        painter.setPen(QPen(QColor("#292e35"), 4))
        for x in range(4 + variant, width, 25):
            painter.drawLine(x, 0, width - x, height)
        painter.setPen(QPen(QColor(235, 241, 244, 90), 1))
        for y in range(6, height, 12):
            painter.drawLine(0, y, width, y)
