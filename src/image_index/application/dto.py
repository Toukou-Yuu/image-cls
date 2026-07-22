from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from image_index.domain.ingestion import ArtifactDescriptor


@dataclass(frozen=True, slots=True)
class ConfigIssue:
    field: str
    message: str


@dataclass(frozen=True, slots=True)
class ConfigSnapshot:
    path: Path
    yaml_text: str
    redacted_yaml_text: str
    restart_required: bool = False


@dataclass(frozen=True, slots=True)
class SaveConfigResult:
    saved: bool
    issues: tuple[ConfigIssue, ...] = ()
    restart_required: bool = False


@dataclass(frozen=True, slots=True)
class ProviderHealth:
    ok: bool
    message: str
    latency_ms: float | None = None


@dataclass(frozen=True, slots=True)
class ImagePayload:
    data: bytes
    media_type: str
    label: str = "image"


@dataclass(frozen=True, slots=True)
class VisionRequest:
    images: tuple[ImagePayload, ...]
    prompt: str
    prompt_version: str
    schema_version: str


@dataclass(frozen=True, slots=True)
class EmbeddingRequest:
    images: tuple[ImagePayload, ...]
    progress_callback: Callable[[int, int], None] | None = field(
        default=None, compare=False, repr=False
    )


@dataclass(frozen=True, slots=True)
class ContentAnnotation:
    themes: tuple[str, ...]
    scene: str
    activities: tuple[str, ...]
    subject_categories: tuple[str, ...]
    description: str
    confidence: float
    schema_version: str
    provider_profile: str
    model: str
    prompt_version: str

    def as_payload(self) -> dict[str, Any]:
        return {
            "themes": list(self.themes),
            "scene": self.scene,
            "activities": list(self.activities),
            "subject_categories": list(self.subject_categories),
            "description": self.description,
            "confidence": self.confidence,
            "schema_version": self.schema_version,
            "provider_profile": self.provider_profile,
            "model": self.model,
            "prompt_version": self.prompt_version,
        }


@dataclass(frozen=True, slots=True)
class EmbeddingResult:
    vector: tuple[float, ...]
    dimension: int
    normalized: bool
    l2_norm: float
    provider_profile: str
    model: str


@dataclass(frozen=True, slots=True)
class AnalysisSource:
    image_id: str
    absolute_path: Path
    media_type: str
    width: int
    height: int
    frame_count: int
    artifacts: tuple[ArtifactDescriptor, ...]


@dataclass(frozen=True, slots=True)
class StoredFeature:
    image_id: str
    kind: str
    space_key: str
    payload: dict[str, Any] | None = None
    vector_blob: bytes | None = None
    dimension: int | None = None
    dtype: str | None = None
    l2_norm: float | None = None
    model_run_id: str | None = None


@dataclass(frozen=True, slots=True)
class VectorRecord:
    image_id: str
    vector_blob: bytes
    dimension: int


@dataclass(frozen=True, slots=True)
class SearchHit:
    image_id: str
    similarity: float


@dataclass(frozen=True, slots=True)
class RemoteActivity:
    visible: bool = False
    task_name: str = ""
    total_requests: int = 0
    completed_requests: int = 0
    active_requests: int = 0
    failed_requests: int = 0

    @property
    def is_batch(self) -> bool:
        return self.total_requests > 1

    @property
    def progress(self) -> float:
        if self.total_requests <= 0:
            return 0.0
        return min(1.0, max(0.0, self.completed_requests / self.total_requests))


@dataclass(frozen=True, slots=True)
class ContentAnalysisEvent:
    kind: str
    image_id: str | None = None
