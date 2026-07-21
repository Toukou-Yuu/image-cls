from __future__ import annotations

import hashlib
from pathlib import Path

from image_index.application.config import WatchedRootConfig
from image_index.application.ingestion import StabilityTracker
from image_index.domain.ingestion import FileEventKind, FileObservation, RootEvent, StabilityState
from image_index.infrastructure.filesystem.discovery import (
    RootWatcherService,
    observe_file,
    scan_root,
)
from image_index.infrastructure.filesystem.fingerprints import (
    full_content_hash,
    quick_fingerprint,
)


def _observation(path: Path, *, size: int = 10, modified_ns: int = 20) -> FileObservation:
    return FileObservation(
        root_id="root",
        root_path=path.parent,
        absolute_path=path,
        relative_path=path.name,
        byte_size=size,
        modified_ns=modified_ns,
        file_identity="1:2",
    )


def test_stability_requires_two_equal_samples_and_window(tmp_path: Path) -> None:
    tracker = StabilityTracker(stable_seconds=5, max_wait_seconds=30)
    initial = _observation(tmp_path / "image.png")
    changed = _observation(tmp_path / "image.png", size=11, modified_ns=21)

    assert tracker.observe(initial, now=0) is StabilityState.WAITING
    assert tracker.observe(changed, now=4) is StabilityState.WAITING
    assert tracker.observe(changed, now=8) is StabilityState.WAITING
    assert tracker.observe(changed, now=9) is StabilityState.STABLE
    assert tracker.pending_count == 0


def test_stability_timeout_and_missing(tmp_path: Path) -> None:
    tracker = StabilityTracker(stable_seconds=5, max_wait_seconds=10)
    observation = _observation(tmp_path / "image.png")
    assert tracker.observe(observation, now=0) is StabilityState.WAITING
    assert tracker.observe(observation, now=11) is StabilityState.TIMED_OUT
    assert tracker.missing(str(observation.absolute_path)) is StabilityState.MISSING


def test_iterative_scan_filters_temporary_and_unsupported_files(tmp_path: Path) -> None:
    root_path = tmp_path / "library"
    nested = root_path / "nested"
    nested.mkdir(parents=True)
    (root_path / "one.JPG").write_bytes(b"one")
    (nested / "two.png").write_bytes(b"two")
    (root_path / "pending.crdownload").write_bytes(b"pending")
    (root_path / "notes.txt").write_text("ignore", encoding="utf-8")
    root = WatchedRootConfig(id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa", path=str(root_path))

    observations = list(
        scan_root(
            root,
            allowed_extensions={".jpg", ".png"},
            temporary_extensions={".crdownload"},
        )
    )

    assert {item.relative_path for item in observations} == {"one.JPG", "nested\\two.png"}
    assert observe_file(root, root_path / "missing.png") is None


def test_quick_and_full_fingerprints_are_deterministic(tmp_path: Path) -> None:
    path = tmp_path / "payload.bin"
    payload = bytes(range(256)) * 100
    path.write_bytes(payload)
    assert quick_fingerprint(path, 4096) == quick_fingerprint(path, 4096)
    assert full_content_hash(path) == hashlib.sha256(payload).hexdigest()


def test_watcher_queue_overflow_requests_reconciliation(tmp_path: Path) -> None:
    watcher = RootWatcherService(capacity=1)
    watcher.put(RootEvent(FileEventKind.CREATED, "root", tmp_path / "one.png"))
    watcher.put(RootEvent(FileEventKind.CREATED, "root", tmp_path / "two.png"))
    assert watcher.consume_reconciliation_flag()
    assert len(watcher.drain()) == 1
