from __future__ import annotations

import hashlib
import math
import os
import tempfile
from pathlib import Path

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColorSpace, QImage, QImageReader, QImageWriter

from image_index.application.worker_protocol import PreprocessOptions
from image_index.domain.ingestion import ArtifactDescriptor, ImageProbeResult
from image_index.infrastructure.filesystem.fingerprints import (
    full_content_hash,
    quick_fingerprint,
)


class PreprocessError(RuntimeError):
    def __init__(self, error_type: str, message: str, *, retryable: bool = False) -> None:
        super().__init__(message)
        self.error_type = error_type
        self.retryable = retryable


_MEDIA_TYPES = {
    b"jpeg": "image/jpeg",
    b"jpg": "image/jpeg",
    b"png": "image/png",
    b"webp": "image/webp",
    b"gif": "image/gif",
}


def _fit(size: QSize, max_edge: int) -> QSize:
    if size.width() <= max_edge and size.height() <= max_edge:
        return size
    scale = max_edge / max(size.width(), size.height())
    return QSize(max(1, round(size.width() * scale)), max(1, round(size.height() * scale)))


def _to_srgb(image: QImage) -> QImage:
    color_space = image.colorSpace()
    if color_space.isValid() and color_space != QColorSpace(QColorSpace.NamedColorSpace.SRgb):
        converted = image.convertedToColorSpace(QColorSpace(QColorSpace.NamedColorSpace.SRgb))
        if not converted.isNull():
            return converted
    return image


class AtomicArtifactStore:
    def __init__(self, cache_root: Path) -> None:
        self.cache_root = cache_root.resolve()

    def _target(self, relative_path: str) -> Path:
        target = (self.cache_root / relative_path).resolve()
        if self.cache_root not in target.parents:
            raise PreprocessError("CACHE_PATH", "artifact path escaped cache root")
        return target

    def save_image(
        self,
        image: QImage,
        *,
        relative_path: str,
        image_format: str,
        quality: int,
        kind: str,
        variant: str,
        cache_version: str,
    ) -> ArtifactDescriptor:
        target = self._target(relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        file_descriptor, temporary_name = tempfile.mkstemp(
            prefix=f".{target.name}.", suffix=".tmp", dir=target.parent
        )
        os.close(file_descriptor)
        temporary = Path(temporary_name)
        try:
            writer = QImageWriter(str(temporary), image_format.encode("ascii"))
            writer.setQuality(quality)
            if not writer.write(image):
                message = writer.errorString()
                del writer
                raise PreprocessError("CACHE_WRITE", message)
            del writer
            with temporary.open("r+b") as handle:
                os.fsync(handle.fileno())
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        digest = hashlib.sha256(target.read_bytes()).hexdigest()
        return ArtifactDescriptor(
            kind=kind,
            variant=variant,
            cache_version=cache_version,
            relative_path=target.relative_to(self.cache_root).as_posix(),
            width=image.width(),
            height=image.height(),
            byte_size=target.stat().st_size,
            content_hash=digest,
        )

    def validate(self, descriptor: ArtifactDescriptor) -> bool:
        try:
            target = self._target(descriptor.relative_path)
            if not target.is_file() or target.stat().st_size != descriptor.byte_size:
                return False
            return hashlib.sha256(target.read_bytes()).hexdigest() == descriptor.content_hash
        except OSError:
            return False

    def repair_token(self, descriptors: tuple[ArtifactDescriptor, ...]) -> str:
        digest = hashlib.sha256()
        if not descriptors:
            digest.update(b"missing-all-artifacts")
        for descriptor in sorted(descriptors, key=lambda item: item.relative_path):
            digest.update(descriptor.relative_path.encode("utf-8"))
            try:
                info = self._target(descriptor.relative_path).stat()
            except OSError:
                digest.update(b":missing")
            else:
                digest.update(f":{info.st_size}:{info.st_mtime_ns}".encode())
        return digest.hexdigest()[:16]


def _read_frame(path: Path, index: int, max_edge: int) -> QImage:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    reader.setDecideFormatFromContent(True)
    size = reader.size()
    if size.isValid():
        reader.setScaledSize(_fit(size, max_edge))
    image = QImage()
    for _frame_index in range(index + 1):
        image = reader.read()
        if image.isNull():
            break
    if image.isNull():
        raise PreprocessError("DECODE_FAILED", f"frame {index}: {reader.errorString()}")
    return _to_srgb(image)


def preprocess_image(path: Path, options: PreprocessOptions) -> ImageProbeResult:
    before = path.stat()
    quick = quick_fingerprint(path, options.quick_hash_sample_bytes)
    content_hash = full_content_hash(path)
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    reader.setDecideFormatFromContent(True)
    QImageReader.setAllocationLimit(options.allocation_limit_mb)
    if not reader.canRead():
        raise PreprocessError("UNSUPPORTED_OR_CORRUPT", reader.errorString())
    natural_size = reader.size()
    if not natural_size.isValid() or natural_size.width() <= 0 or natural_size.height() <= 0:
        raise PreprocessError("INVALID_DIMENSIONS", "image dimensions are unavailable")
    pixels = natural_size.width() * natural_size.height()
    if pixels > options.max_pixels:
        raise PreprocessError(
            "PIXEL_LIMIT",
            f"image has {pixels} pixels; limit is {options.max_pixels}",
        )
    image_format = bytes(reader.format().data()).lower()
    media_type = _MEDIA_TYPES.get(image_format)
    if media_type is None:
        raise PreprocessError("UNSUPPORTED_FORMAT", image_format.decode(errors="replace"))
    frame_count = max(1, reader.imageCount())
    primary = _read_frame(path, 0, options.max_edge)
    has_alpha = primary.hasAlphaChannel()
    extension = "png" if has_alpha else "jpg"
    encoding = "PNG" if has_alpha else "JPG"
    relative_root = Path("preprocess") / options.cache_version / content_hash[:2] / content_hash
    store = AtomicArtifactStore(options.cache_dir)
    artifacts: list[ArtifactDescriptor] = []

    preview_relative = (relative_root / f"preview.{extension}").as_posix()
    artifacts.append(
        store.save_image(
            primary,
            relative_path=preview_relative,
            image_format=encoding,
            quality=options.jpeg_quality,
            kind="preview",
            variant=str(options.max_edge),
            cache_version=options.cache_version,
        )
    )
    for edge in options.thumbnail_edges:
        thumbnail = primary.scaled(
            _fit(primary.size(), edge),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        artifacts.append(
            store.save_image(
                thumbnail,
                relative_path=(relative_root / f"thumb-{edge}.{extension}").as_posix(),
                image_format=encoding,
                quality=options.jpeg_quality,
                kind="thumbnail",
                variant=str(edge),
                cache_version=options.cache_version,
            )
        )

    sampled_frames = min(frame_count, options.animated_frame_limit)
    if frame_count > 1 and sampled_frames > 1:
        indexes = sorted(
            {
                round(value)
                for value in [
                    i * (frame_count - 1) / (sampled_frames - 1) for i in range(sampled_frames)
                ]
            }
        )
        for index in indexes:
            frame = _read_frame(path, index, options.max_edge)
            artifacts.append(
                store.save_image(
                    frame,
                    relative_path=(relative_root / f"frame-{index:04d}.png").as_posix(),
                    image_format="PNG",
                    quality=options.jpeg_quality,
                    kind="animation_frame",
                    variant=str(index),
                    cache_version=options.cache_version,
                )
            )

    ratio = max(primary.width() / primary.height(), primary.height() / primary.width())
    if ratio >= options.long_image_slice_ratio:
        vertical = primary.height() >= primary.width()
        cross = primary.width() if vertical else primary.height()
        long_side = primary.height() if vertical else primary.width()
        window = max(1, round(cross * options.long_image_slice_ratio))
        stride = max(1, round(window * (1 - options.long_image_slice_overlap)))
        slice_count = min(
            options.long_image_max_slices,
            max(1, math.ceil(max(0, long_side - window) / stride) + 1),
        )
        for index in range(slice_count):
            offset = min(index * stride, max(0, long_side - window))
            rect = (
                QRect(0, offset, primary.width(), min(window, primary.height() - offset))
                if vertical
                else QRect(offset, 0, min(window, primary.width() - offset), primary.height())
            )
            sliced = primary.copy(rect)
            artifacts.append(
                store.save_image(
                    sliced,
                    relative_path=(relative_root / f"slice-{index:03d}.{extension}").as_posix(),
                    image_format=encoding,
                    quality=options.jpeg_quality,
                    kind="long_slice",
                    variant=str(index),
                    cache_version=options.cache_version,
                )
            )

    after = path.stat()
    if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
        raise PreprocessError("FILE_CHANGED", "source changed during preprocessing", retryable=True)
    return ImageProbeResult(
        media_type=media_type,
        width=primary.width(),
        height=primary.height(),
        frame_count=frame_count,
        has_alpha=has_alpha,
        quick_fingerprint=quick,
        content_hash=content_hash,
        artifacts=tuple(artifacts),
    )
