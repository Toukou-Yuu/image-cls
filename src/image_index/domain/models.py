from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum
from uuid import UUID, uuid4


def utc_now() -> datetime:
    return datetime.now(UTC)


class ProjectionKind(StrEnum):
    CONTENT = "content"
    STYLE = "style"
    CLUSTER = "cluster"


class UiLoadState(StrEnum):
    LOADING = "loading"
    READY = "ready"
    EMPTY = "empty"
    ERROR = "error"
    OFFLINE = "offline"
    PAUSED = "paused"


@dataclass(frozen=True, slots=True)
class GalleryItem:
    id: str
    title: str
    subtitle: str
    image_url: str
    group: str
    similarity: float
    tags: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class GalleryGroup:
    id: str
    title: str
    count: int
    items: tuple[GalleryItem, ...]


@dataclass(frozen=True, slots=True)
class InspectorDetails:
    item_id: str
    title: str
    summary: str
    image_url: str
    tags: tuple[str, ...]
    similarity: float
    source: str = "DEMO DATA"


@dataclass(frozen=True, slots=True)
class SystemStatus:
    cpu_percent: float
    ram_percent: float
    gpu_percent: float | None
    gpu_memory_percent: float | None
    database_state: str
    queue_depth: int
    remote_paused: bool
    sampled_at: datetime = field(default_factory=utc_now)


@dataclass(frozen=True, slots=True)
class ImageRecord:
    id: UUID = field(default_factory=uuid4)
    fingerprint: str = ""
    media_type: str = "image/unknown"
    width: int | None = None
    height: int | None = None
    byte_size: int = 0
    created_at: datetime = field(default_factory=utc_now)
