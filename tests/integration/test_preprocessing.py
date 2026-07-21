from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
from PySide6.QtGui import QColor, QImage, QImageReader

from image_index.application.worker_protocol import PreprocessOptions
from image_index.infrastructure.filesystem.preprocessing import (
    AtomicArtifactStore,
    PreprocessError,
    preprocess_image,
)


def _options(tmp_path: Path, **changes: object) -> PreprocessOptions:
    values: dict[str, object] = {
        "cache_dir": tmp_path / "cache",
        "cache_version": "thumb-v1",
        "thumbnail_edges": (256, 768),
        "max_edge": 2048,
        "jpeg_quality": 88,
        "max_pixels": 120_000_000,
        "allocation_limit_mb": 512,
        "animated_frame_limit": 12,
        "long_image_slice_ratio": 3.0,
        "long_image_max_slices": 12,
        "long_image_slice_overlap": 0.1,
        "quick_hash_sample_bytes": 4096,
        "timeout_seconds": 30,
    }
    values.update(changes)
    return PreprocessOptions(**values)  # type: ignore[arg-type]


def _save_image(path: Path, width: int, height: int, *, alpha: bool = False) -> None:
    image_format = QImage.Format.Format_ARGB32 if alpha else QImage.Format.Format_RGB32
    image = QImage(width, height, image_format)
    image.fill(QColor(25, 110, 220, 100 if alpha else 255))
    assert image.save(str(path))


def _snapshot(path: Path) -> tuple[str, int, int, str]:
    info = path.stat()
    return (
        str(path.resolve()),
        info.st_size,
        info.st_mtime_ns,
        hashlib.sha256(path.read_bytes()).hexdigest(),
    )


@pytest.mark.integration
@pytest.mark.parametrize("suffix", [".jpg", ".png", ".webp"])
def test_generates_two_full_color_thumbnails_without_touching_source(
    tmp_path: Path, suffix: str
) -> None:
    source = tmp_path / f"source{suffix}"
    _save_image(source, 1200, 800, alpha=suffix == ".png")
    before = _snapshot(source)

    result = preprocess_image(source, _options(tmp_path))

    thumbnails = [item for item in result.artifacts if item.kind == "thumbnail"]
    assert {item.variant for item in thumbnails} == {"256", "768"}
    assert all((tmp_path / "cache" / item.relative_path).is_file() for item in thumbnails)
    decoded = QImage(str(tmp_path / "cache" / thumbnails[0].relative_path))
    assert not decoded.isNull()
    assert decoded.pixelColor(decoded.width() // 2, decoded.height() // 2).blue() > 100
    assert _snapshot(source) == before


@pytest.mark.integration
def test_transparent_image_uses_png_artifacts(tmp_path: Path) -> None:
    source = tmp_path / "transparent.png"
    _save_image(source, 300, 200, alpha=True)
    result = preprocess_image(source, _options(tmp_path))
    assert result.has_alpha
    assert all(item.relative_path.endswith(".png") for item in result.artifacts)


@pytest.mark.integration
def test_long_image_is_sliced_with_limit(tmp_path: Path) -> None:
    source = tmp_path / "long.png"
    _save_image(source, 120, 1600)
    result = preprocess_image(
        source,
        _options(tmp_path, long_image_slice_ratio=3.0, long_image_max_slices=4),
    )
    slices = [item for item in result.artifacts if item.kind == "long_slice"]
    assert len(slices) == 4


@pytest.mark.integration
def test_pixel_limit_and_corrupt_image_fail_safely(tmp_path: Path) -> None:
    large = tmp_path / "large.png"
    _save_image(large, 200, 200)
    with pytest.raises(PreprocessError, match="limit") as error:
        preprocess_image(large, _options(tmp_path, max_pixels=10_000))
    assert error.value.error_type == "PIXEL_LIMIT"

    corrupt = tmp_path / "corrupt.png"
    corrupt.write_bytes(b"not an image")
    with pytest.raises(PreprocessError) as corrupt_error:
        preprocess_image(corrupt, _options(tmp_path))
    assert corrupt_error.value.error_type == "UNSUPPORTED_OR_CORRUPT"


@pytest.mark.integration
def test_cache_validation_detects_corruption(tmp_path: Path) -> None:
    source = tmp_path / "source.png"
    _save_image(source, 200, 100)
    result = preprocess_image(source, _options(tmp_path))
    descriptor = result.artifacts[0]
    store = AtomicArtifactStore(tmp_path / "cache")
    assert store.validate(descriptor)
    (tmp_path / "cache" / descriptor.relative_path).write_bytes(b"broken")
    assert not store.validate(descriptor)


@pytest.mark.integration
def test_generated_gif_is_probed_and_thumbnail_created(tmp_path: Path) -> None:
    source = tmp_path / "sample.gif"
    source.write_bytes(
        bytes.fromhex(
            "47494638396101000100800000000000ffffff"
            "21f904000a0000002c0000000001000100000202440100"
            "21f904000a0000002c00000000010001000002024c0100"
            "3b"
        )
    )
    reader = QImageReader(str(source))
    assert reader.canRead()
    result = preprocess_image(source, _options(tmp_path))
    assert result.media_type == "image/gif"
    assert result.frame_count == 2
    assert len([item for item in result.artifacts if item.kind == "animation_frame"]) == 2
    assert any(item.kind == "thumbnail" for item in result.artifacts)


@pytest.mark.integration
def test_exif_orientation_is_applied(tmp_path: Path) -> None:
    source = tmp_path / "rotated.jpg"
    _save_image(source, 40, 20)
    jpeg = source.read_bytes()
    exif_payload = bytes.fromhex("45786966000049492a0008000000010012010300010000000600000000000000")
    app1 = b"\xff\xe1" + (len(exif_payload) + 2).to_bytes(2, "big") + exif_payload
    source.write_bytes(jpeg[:2] + app1 + jpeg[2:])

    result = preprocess_image(source, _options(tmp_path))

    assert (result.width, result.height) == (20, 40)
    preview = next(item for item in result.artifacts if item.kind == "preview")
    assert (preview.width, preview.height) == (20, 40)
