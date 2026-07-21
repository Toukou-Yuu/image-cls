from __future__ import annotations

import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path

import pytest

from image_index.application.config import WatchedRootConfig
from image_index.infrastructure.filesystem.discovery import scan_root


@pytest.mark.integration
def test_scan_20k_entries_has_bounded_memory(
    tmp_path: Path, record_property: Callable[[str, object], None]
) -> None:
    library = tmp_path / "scale-library"
    for directory_index in range(20):
        directory = library / f"batch-{directory_index:02d}"
        directory.mkdir(parents=True)
        for file_index in range(1000):
            (directory / f"image-{file_index:04d}.jpg").touch()
    root = WatchedRootConfig(id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", path=str(library))

    tracemalloc.start()
    started = time.perf_counter()
    count = sum(
        1
        for _ in scan_root(
            root,
            allowed_extensions={".jpg"},
            temporary_extensions={".part"},
        )
    )
    elapsed = time.perf_counter() - started
    _current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    record_property("scan_seconds", round(elapsed, 3))
    record_property("scan_peak_mib", round(peak / 1024 / 1024, 3))

    assert count == 20_000
    assert peak < 64 * 1024 * 1024
    assert elapsed < 30
