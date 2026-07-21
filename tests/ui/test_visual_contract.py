from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QSize, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine

from image_index.bootstrap import _load_fonts
from image_index.ui.mock_image_provider import MockImageProvider


@pytest.mark.ui
def test_bundled_pixel_fonts_are_exact_matches(qapp: object, project_root: Path) -> None:
    ready, diagnostic = _load_fonts(project_root)
    assert ready, diagnostic


@pytest.mark.ui
def test_mock_thumbnails_preserve_full_colour(qapp: object) -> None:
    provider = MockImageProvider()
    for index in range(24):
        actual_size = QSize()
        image = provider.requestImage(str(index), actual_size, QSize(96, 64))
        assert actual_size == QSize(96, 64)
        colors = {
            image.pixelColor(x, y).getRgb()[:3]
            for y in range(image.height())
            for x in range(image.width())
        }
        assert len(colors) > 16
        assert any(red != green or green != blue for red, green, blue in colors)


def test_qml_palette_contains_only_black_and_white(project_root: Path) -> None:
    qml_root = project_root / "src/image_index/ui/qml"
    color_literal = re.compile(r"#[0-9a-fA-F]{6}")
    colors = {
        match.group(0).lower()
        for qml_path in qml_root.rglob("*.qml")
        for match in color_literal.finditer(qml_path.read_text(encoding="utf-8"))
    }
    assert colors == {"#000000", "#ffffff"}


@pytest.mark.ui
def test_pixel_grid_helpers_map_to_physical_pixels(
    qapp: object,
    project_root: Path,
) -> None:
    qml_dir = project_root / "src/image_index/ui/qml"
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(
        b'import QtQuick\nimport "components"\n'
        b"QtObject { property real line: PixelTheme.hairline(1.25); "
        b"property real aligned: PixelTheme.snap(3.3, 1.25) }",
        QUrl.fromLocalFile(str(qml_dir / "VisualContractProbe.qml")),
    )
    probe = component.create()
    assert probe is not None, [error.toString() for error in component.errors()]
    try:
        assert probe.property("line") == pytest.approx(0.8)
        assert probe.property("aligned") == pytest.approx(3.2)
    finally:
        probe.deleteLater()
