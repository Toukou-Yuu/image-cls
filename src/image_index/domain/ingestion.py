from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path


def utc_now() -> datetime:
    return datetime.now(UTC)


class RootWatchMode(StrEnum):
    NATIVE = "native"
    POLLING = "polling"
    PAUSED = "paused"
    ERROR = "error"


class FileEventKind(StrEnum):
    CREATED = "created"
    MODIFIED = "modified"
    MOVED = "moved"
    DELETED = "deleted"


class StabilityState(StrEnum):
    WAITING = "waiting"
    STABLE = "stable"
    TIMED_OUT = "timed_out"
    MISSING = "missing"


@dataclass(frozen=True, slots=True)
class FileObservation:
    root_id: str
    root_path: Path
    absolute_path: Path
    relative_path: str
    byte_size: int
    modified_ns: int
    file_identity: str
    observed_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class RootEvent:
    kind: FileEventKind
    root_id: str
    path: Path
    destination: Path | None = None


@dataclass(frozen=True, slots=True)
class RootStatus:
    root_id: str
    mode: RootWatchMode
    message: str = ""


@dataclass(frozen=True, slots=True)
class ArtifactDescriptor:
    kind: str
    variant: str
    cache_version: str
    relative_path: str
    width: int
    height: int
    byte_size: int
    content_hash: str


@dataclass(frozen=True, slots=True)
class ImageProbeResult:
    media_type: str
    width: int
    height: int
    frame_count: int
    has_alpha: bool
    quick_fingerprint: str
    content_hash: str
    artifacts: tuple[ArtifactDescriptor, ...] = ()


@dataclass(frozen=True, slots=True)
class CatalogItem:
    location_id: str
    image_id: str
    title: str
    absolute_path: str
    thumbnail_url: str
    media_type: str
    width: int
    height: int
    byte_size: int
    is_online: bool
    state: str = "WAITING_FOR_ANALYSIS"


@dataclass(frozen=True, slots=True)
class CatalogSummary:
    online_locations: int = 0
    unique_images: int = 0
    duplicate_locations: int = 0


@dataclass(frozen=True, slots=True)
class IngestionStatus:
    roots: int = 0
    online_roots: int = 0
    discovered: int = 0
    stabilizing: int = 0
    preprocessing: int = 0
    retry_pending: int = 0
    completed: int = 0
    failed: int = 0
    ready_locations: int = 0
    unique_images: int = 0
    duplicate_locations: int = 0
    reconciliation_required: bool = False
