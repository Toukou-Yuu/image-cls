from __future__ import annotations

import re
from pathlib import Path

import pytest
from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtQuick import QQuickItem

from image_index.bootstrap import _load_fonts


@pytest.mark.ui
def test_bundled_pixel_fonts_are_exact_matches(qapp: object, project_root: Path) -> None:
    ready, diagnostic = _load_fonts(project_root)
    assert ready, diagnostic


def test_qml_palette_contains_only_black_and_white(project_root: Path) -> None:
    qml_root = project_root / "src/image_index/ui/qml"
    color_literal = re.compile(r"#[0-9a-fA-F]{6}")
    colors = {
        match.group(0).lower()
        for qml_path in qml_root.rglob("*.qml")
        for match in color_literal.finditer(qml_path.read_text(encoding="utf-8"))
    }
    assert colors == {"#000000", "#ffffff"}


def test_content_similarity_panel_uses_real_results_and_scrolls(project_root: Path) -> None:
    components = project_root / "src/image_index/ui/qml/components"
    inspector = (components / "InspectorPanel.qml").read_text(encoding="utf-8")
    similarity = (components / "SimilarityPanel.qml").read_text(encoding="utf-8")

    assert "ScrollBar.vertical.policy: ScrollBar.AsNeeded" in inspector
    assert "ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }" in similarity
    assert "model: appViewModel.searchModel" in similarity
    assert "IMG_03456.png" not in inspector
    assert "IMG_01287.png" not in inspector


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


@pytest.mark.ui
def test_pixel_pattern_has_constant_visual_object_count(
    qapp: object,
    project_root: Path,
) -> None:
    qml_dir = project_root / "src/image_index/ui/qml"
    engine = QQmlEngine()
    component = QQmlComponent(engine)
    component.setData(
        b'import QtQuick\nimport "components"\n'
        b"PixelPattern { width: 1410; height: 108 }",
        QUrl.fromLocalFile(str(qml_dir / "PixelPatternProbe.qml")),
    )
    pattern = component.create()
    assert isinstance(pattern, QQuickItem), [error.toString() for error in component.errors()]
    try:
        QCoreApplication.processEvents()
        assert len(pattern.childItems()) == 1
        assert len(pattern.findChildren(QQuickItem)) < 10
    finally:
        pattern.deleteLater()
