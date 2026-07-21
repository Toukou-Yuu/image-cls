from __future__ import annotations

import time
from dataclasses import replace
from pathlib import Path

from PySide6.QtGui import QColor, QImage

from image_index.application.worker_protocol import (
    PreprocessFailure,
    PreprocessOptions,
    PreprocessRequest,
    PreprocessResult,
    PreprocessStarted,
    WorkProgress,
    WorkRequest,
    WorkResult,
)
from image_index.domain.ingestion import FileObservation
from image_index.worker.gateway import SpawnWorkerGateway


def test_spawn_worker_completes_fake_lifecycle() -> None:
    gateway = SpawnWorkerGateway(capacity=32)
    events: list[object] = []
    gateway.start()
    try:
        gateway.submit(WorkRequest(job_id="worker-test", scenario="success"))
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline and not any(isinstance(e, WorkResult) for e in events):
            gateway.drain(events.append)
            time.sleep(0.03)
        assert any(isinstance(event, WorkProgress) for event in events)
        assert any(isinstance(event, WorkResult) for event in events)
    finally:
        gateway.shutdown()


def test_spawn_worker_preprocesses_generated_image(tmp_path: Path) -> None:
    source = tmp_path / "generated.png"
    image = QImage(320, 200, QImage.Format.Format_RGB32)
    image.fill(QColor(20, 80, 180))
    assert image.save(str(source))
    info = source.stat()
    request = PreprocessRequest(
        job_id="preprocess-test",
        observation=FileObservation(
            root_id="root",
            root_path=tmp_path,
            absolute_path=source,
            relative_path=source.name,
            byte_size=info.st_size,
            modified_ns=info.st_mtime_ns,
            file_identity=f"{info.st_dev}:{info.st_ino}",
        ),
        options=PreprocessOptions(
            cache_dir=tmp_path / "cache",
            cache_version="thumb-v1",
            thumbnail_edges=(256, 768),
            max_edge=2048,
            jpeg_quality=88,
            max_pixels=120_000_000,
            allocation_limit_mb=512,
            animated_frame_limit=12,
            long_image_slice_ratio=3.0,
            long_image_max_slices=12,
            long_image_slice_overlap=0.1,
            quick_hash_sample_bytes=4096,
            timeout_seconds=30,
        ),
    )
    gateway = SpawnWorkerGateway(capacity=32)
    events: list[object] = []
    gateway.start()
    try:
        gateway.submit(request)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not any(
            isinstance(event, PreprocessResult) for event in events
        ):
            gateway.drain(events.append)
            time.sleep(0.03)
        assert any(isinstance(event, PreprocessStarted) for event in events)
        result = next(event for event in events if isinstance(event, PreprocessResult))
        assert result.result.width == 320
        assert {item.variant for item in result.result.artifacts if item.kind == "thumbnail"} == {
            "256",
            "768",
        }
        after = source.stat()
        assert (after.st_size, after.st_mtime_ns) == (info.st_size, info.st_mtime_ns)
    finally:
        gateway.shutdown()


def test_preprocess_timeout_restarts_worker(tmp_path: Path) -> None:
    source = tmp_path / "large.png"
    image = QImage(2400, 2400, QImage.Format.Format_RGB32)
    image.fill(QColor(40, 120, 200))
    assert image.save(str(source))
    info = source.stat()
    options = PreprocessOptions(
        cache_dir=tmp_path / "cache",
        cache_version="thumb-v1",
        thumbnail_edges=(256, 768),
        max_edge=2048,
        jpeg_quality=88,
        max_pixels=120_000_000,
        allocation_limit_mb=512,
        animated_frame_limit=12,
        long_image_slice_ratio=3.0,
        long_image_max_slices=12,
        long_image_slice_overlap=0.1,
        quick_hash_sample_bytes=4096,
        timeout_seconds=30,
    )
    request = PreprocessRequest(
        job_id="timeout-test",
        observation=FileObservation(
            root_id="root",
            root_path=tmp_path,
            absolute_path=source,
            relative_path=source.name,
            byte_size=info.st_size,
            modified_ns=info.st_mtime_ns,
            file_identity=f"{info.st_dev}:{info.st_ino}",
        ),
        options=replace(options, timeout_seconds=0),
    )
    gateway = SpawnWorkerGateway(capacity=32)
    events: list[object] = []
    gateway.start()
    try:
        gateway.submit(request)
        deadline = time.monotonic() + 8
        while time.monotonic() < deadline and not any(
            isinstance(event, PreprocessFailure) for event in events
        ):
            gateway.drain(events.append)
            time.sleep(0.005)
        failure = next(event for event in events if isinstance(event, PreprocessFailure))
        assert failure.error_type == "DECODE_TIMEOUT"
        assert failure.retryable
    finally:
        gateway.shutdown()


def test_idle_worker_crash_is_detected_and_restarted() -> None:
    gateway = SpawnWorkerGateway(capacity=32)
    events: list[object] = []
    gateway.start()
    try:
        process = gateway._process  # pyright: ignore[reportPrivateUsage]
        process.terminate()
        process.join(timeout=2)
        gateway.drain(events.append)
        gateway.submit(WorkRequest(job_id="after-crash", scenario="success"))
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline and not any(
            isinstance(event, WorkResult) for event in events
        ):
            gateway.drain(events.append)
            time.sleep(0.03)
        assert any(isinstance(event, WorkResult) for event in events)
    finally:
        gateway.shutdown()
