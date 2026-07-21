from __future__ import annotations

import os
import queue
import stat
import threading
from collections.abc import Iterator
from pathlib import Path

from watchdog.events import FileSystemEvent, FileSystemEventHandler, FileSystemMovedEvent
from watchdog.observers import Observer
from watchdog.observers.api import BaseObserver
from watchdog.observers.polling import PollingObserver

from image_index.application.config import WatchedRootConfig
from image_index.domain.ingestion import (
    FileEventKind,
    FileObservation,
    RootEvent,
    RootStatus,
    RootWatchMode,
)

_WINDOWS_REPARSE_POINT = 0x400


def _is_reparse_point(path: Path, stat_result: os.stat_result | None = None) -> bool:
    try:
        info = stat_result or path.stat(follow_symlinks=False)
    except OSError:
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & _WINDOWS_REPARSE_POINT) or stat.S_ISLNK(info.st_mode)


def observe_file(root: WatchedRootConfig, path: Path) -> FileObservation | None:
    try:
        info = path.stat(follow_symlinks=root.follow_links)
    except (FileNotFoundError, OSError):
        return None
    if not stat.S_ISREG(info.st_mode) or (not root.follow_links and _is_reparse_point(path, info)):
        return None
    root_path = Path(root.path)
    try:
        relative = str(path.relative_to(root_path))
    except ValueError:
        return None
    return FileObservation(
        root_id=root.id,
        root_path=root_path,
        absolute_path=path,
        relative_path=relative,
        byte_size=info.st_size,
        modified_ns=info.st_mtime_ns,
        file_identity=f"{info.st_dev}:{info.st_ino}",
    )


def scan_root(
    root: WatchedRootConfig,
    *,
    allowed_extensions: set[str],
    temporary_extensions: set[str],
) -> Iterator[FileObservation]:
    if not root.enabled:
        return
    pending = [Path(root.path)]
    while pending:
        directory = pending.pop()
        try:
            with os.scandir(directory) as entries:
                for entry in entries:
                    path = Path(entry.path)
                    try:
                        if entry.is_dir(follow_symlinks=root.follow_links):
                            if root.recursive and (
                                root.follow_links or not _is_reparse_point(path)
                            ):
                                pending.append(path)
                            continue
                        suffix = path.suffix.lower()
                        if suffix in temporary_extensions or suffix not in allowed_extensions:
                            continue
                        observation = observe_file(root, path)
                        if observation is not None:
                            yield observation
                    except OSError:
                        continue
        except OSError:
            continue


class _EventHandler(FileSystemEventHandler):
    def __init__(self, root_id: str, sink: RootWatcherService) -> None:
        super().__init__()
        self._root_id = root_id
        self._sink = sink

    def on_any_event(self, event: FileSystemEvent) -> None:
        if event.is_directory:
            return
        if isinstance(event, FileSystemMovedEvent):
            self._sink.put(
                RootEvent(
                    FileEventKind.MOVED,
                    self._root_id,
                    Path(os.fsdecode(event.src_path)),
                    Path(os.fsdecode(event.dest_path)),
                )
            )
            return
        mapping = {
            "created": FileEventKind.CREATED,
            "modified": FileEventKind.MODIFIED,
            "deleted": FileEventKind.DELETED,
        }
        kind = mapping.get(event.event_type)
        if kind is not None:
            self._sink.put(RootEvent(kind, self._root_id, Path(os.fsdecode(event.src_path))))


class RootWatcherService:
    def __init__(self, capacity: int = 4096) -> None:
        self._events: queue.Queue[RootEvent] = queue.Queue(maxsize=capacity)
        self._observers: dict[str, BaseObserver] = {}
        self._statuses: dict[str, RootStatus] = {}
        self._reconciliation_required = threading.Event()

    def put(self, event: RootEvent) -> None:
        try:
            self._events.put_nowait(event)
        except queue.Full:
            self._reconciliation_required.set()

    def start(self, roots: list[WatchedRootConfig]) -> None:
        self.update_roots(roots)

    def update_roots(self, roots: list[WatchedRootConfig]) -> None:
        self.shutdown()
        self._statuses.clear()
        for root in roots:
            if not root.enabled:
                self._statuses[root.id] = RootStatus(root.id, RootWatchMode.PAUSED)
                continue
            path = Path(root.path)
            if not path.is_dir():
                self._statuses[root.id] = RootStatus(
                    root.id, RootWatchMode.ERROR, "directory is unavailable"
                )
                continue
            polling = root.path.startswith("\\\\")
            observer: BaseObserver = PollingObserver(timeout=2.0) if polling else Observer()
            try:
                observer.schedule(_EventHandler(root.id, self), root.path, recursive=root.recursive)
                observer.start()
            except OSError as error:
                observer.stop()
                self._statuses[root.id] = RootStatus(root.id, RootWatchMode.ERROR, str(error))
                self._reconciliation_required.set()
                continue
            self._observers[root.id] = observer
            mode = RootWatchMode.POLLING if polling else RootWatchMode.NATIVE
            self._statuses[root.id] = RootStatus(root.id, mode)

    def drain(self, limit: int = 512) -> list[RootEvent]:
        events: list[RootEvent] = []
        for _ in range(max(0, limit)):
            try:
                events.append(self._events.get_nowait())
            except queue.Empty:
                break
        return events

    def statuses(self) -> list[RootStatus]:
        return list(self._statuses.values())

    def consume_reconciliation_flag(self) -> bool:
        was_set = self._reconciliation_required.is_set()
        self._reconciliation_required.clear()
        return was_set

    def scan(
        self,
        root: WatchedRootConfig,
        *,
        allowed_extensions: set[str],
        temporary_extensions: set[str],
    ) -> Iterator[FileObservation]:
        return scan_root(
            root,
            allowed_extensions=allowed_extensions,
            temporary_extensions=temporary_extensions,
        )

    def observe(self, root: WatchedRootConfig, path: Path) -> FileObservation | None:
        return observe_file(root, path)

    def shutdown(self) -> None:
        for observer in self._observers.values():
            observer.stop()
        for observer in self._observers.values():
            observer.join(timeout=2.0)
        self._observers.clear()
