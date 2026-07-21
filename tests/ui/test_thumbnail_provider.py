from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage

from image_index.ui.thumbnail_provider import CachedThumbnailProvider


@pytest.mark.ui
def test_cached_thumbnail_provider_preserves_color_and_blocks_escape(tmp_path: Path) -> None:
    cache = tmp_path / "cache"
    target = cache / "preprocess" / "thumb.png"
    target.parent.mkdir(parents=True)
    image = QImage(200, 100, QImage.Format.Format_RGB32)
    image.fill(QColor(12, 80, 210))
    assert image.save(str(target))
    provider = CachedThumbnailProvider(cache)

    output_size = QSize()
    result = provider.requestImage("preprocess/thumb.png", output_size, QSize(100, 100))
    assert (result.width(), result.height()) == (100, 50)
    assert result.pixelColor(50, 25).blue() > 150
    assert output_size == result.size()

    escaped = provider.requestImage("../../outside.png", QSize(), QSize(64, 64))
    assert (escaped.width(), escaped.height()) == (64, 64)
