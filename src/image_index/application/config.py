from __future__ import annotations

import ntpath
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class AppSettings(StrictModel):
    locale: str = "zh_CN"


class WatchedRootConfig(StrictModel):
    id: str
    path: str
    enabled: bool = True
    recursive: bool = True
    follow_links: bool = False

    @field_validator("id")
    @classmethod
    def id_is_uuid(cls, value: str) -> str:
        UUID(value)
        return value

    @field_validator("path")
    @classmethod
    def path_is_absolute(cls, value: str) -> str:
        path = value.strip()
        if not path or not Path(path).is_absolute():
            raise ValueError("watch root must be an absolute path")
        return str(Path(path))


def normalized_windows_path(value: str) -> str:
    return ntpath.normcase(ntpath.normpath(value.rstrip("\\/")))


class PathSettings(StrictModel):
    data_dir: str = "./user-data"
    database: str = "./user-data/image-index.sqlite3"
    cache_dir: str = "./user-data/cache"
    log_dir: str = "./user-data/logs"
    watched_roots: list[WatchedRootConfig] = Field(
        default_factory=lambda: list[WatchedRootConfig]()
    )

    @model_validator(mode="after")
    def roots_do_not_overlap(self) -> PathSettings:
        normalized: list[tuple[str, str]] = [
            (root.id, normalized_windows_path(root.path)) for root in self.watched_roots
        ]
        for index, (root_id, path) in enumerate(normalized):
            for other_id, other in normalized[index + 1 :]:
                try:
                    common = ntpath.commonpath([path, other])
                except ValueError:
                    continue
                if common in {path, other}:
                    raise ValueError(f"watch roots overlap: {root_id} and {other_id}")
        return self


class UiSettings(StrictModel):
    window_width: int = Field(default=1680, ge=960, le=7680)
    window_height: int = Field(default=960, ge=640, le=4320)
    minimum_width: int = Field(default=1280, ge=960, le=3840)
    minimum_height: int = Field(default=720, ge=640, le=2160)
    theme: Literal["pixel_mono"] = "pixel_mono"
    motion_mode: Literal["quiet", "game"] = "game"
    reduced_motion: bool = False
    respect_os_reduced_motion: bool = True
    sound_enabled: bool = False
    preview_mode: Literal["original"] = "original"
    content_gallery_density: Literal["compact", "comfortable"] = "comfortable"
    catalog_page_size: int = Field(default=256, ge=64, le=1000)
    metrics_refresh_ms: int = Field(default=1000, ge=250, le=10000)


class PreprocessingSettings(StrictModel):
    max_edge: int = Field(default=2048, ge=256, le=16384)
    jpeg_quality: int = Field(default=88, ge=1, le=100)
    animated_frame_limit: int = Field(default=12, ge=1, le=120)
    long_image_slice_ratio: float = Field(default=3.0, ge=1.0, le=20.0)
    long_image_max_slices: int = Field(default=12, ge=1, le=100)
    long_image_slice_overlap: float = Field(default=0.1, ge=0.0, lt=0.5)
    max_pixels: int = Field(default=120_000_000, ge=1_000_000, le=1_000_000_000)
    allocation_limit_mb: int = Field(default=512, ge=64, le=4096)
    decode_timeout_seconds: int = Field(default=30, ge=1, le=600)
    thumbnail_edges: list[int] = Field(default_factory=lambda: [256, 768])
    cache_version: str = "thumb-v1"

    @field_validator("thumbnail_edges")
    @classmethod
    def validate_thumbnail_edges(cls, value: list[int]) -> list[int]:
        if not value or len(value) > 8 or any(edge < 64 or edge > 4096 for edge in value):
            raise ValueError("thumbnail edges must contain 1-8 values between 64 and 4096")
        return sorted(set(value))


class IngestionSettings(StrictModel):
    stability_window_seconds: float = Field(default=5.0, ge=0.0, le=3600.0)
    poll_interval_seconds: float = Field(default=2.0, gt=0.0, le=300.0)
    max_stability_wait_seconds: float = Field(default=900.0, ge=1.0, le=86400.0)
    reconciliation_interval_seconds: float = Field(default=300.0, ge=10.0, le=86400.0)
    temporary_extensions: list[str] = Field(
        default_factory=lambda: [".part", ".crdownload", ".tmp", ".download", ".partial"]
    )
    allowed_extensions: list[str] = Field(
        default_factory=lambda: [".jpg", ".jpeg", ".png", ".webp", ".gif"]
    )
    quick_hash_sample_bytes: int = Field(default=1_048_576, ge=4096, le=16_777_216)

    @field_validator("temporary_extensions", "allowed_extensions")
    @classmethod
    def normalize_extensions(cls, value: list[str]) -> list[str]:
        normalized = sorted(
            {item.lower() if item.startswith(".") else f".{item.lower()}" for item in value}
        )
        if not normalized:
            raise ValueError("extension list cannot be empty")
        return normalized


class QueueSettings(StrictModel):
    capacity: int = Field(default=256, ge=1, le=100000)
    worker_concurrency: int = Field(default=1, ge=1, le=16)
    max_attempts: int = Field(default=3, ge=1, le=20)
    retry_delays_seconds: list[int] = Field(default_factory=lambda: [1, 5, 30])
    lease_seconds: int = Field(default=60, ge=5, le=3600)

    @field_validator("retry_delays_seconds")
    @classmethod
    def validate_delays(cls, value: list[int]) -> list[int]:
        if not value or any(delay < 0 or delay > 86400 for delay in value):
            raise ValueError("must contain delays between 0 and 86400 seconds")
        return value


class ProviderProfile(StrictModel):
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=600.0)
    max_concurrency: int = Field(default=1, ge=1, le=16)
    requests_per_minute: int = Field(default=0, ge=0, le=100000)
    retry_attempts: int = Field(default=3, ge=1, le=20)
    circuit_breaker_threshold: int = Field(default=5, ge=1, le=100)
    circuit_breaker_cooldown_seconds: float = Field(default=60.0, ge=1.0, le=3600.0)
    input_policy: Literal["provider_copy", "original_static_aggregate_special"] = "provider_copy"
    expected_dimension: int | None = Field(default=None, ge=1, le=65536)
    normalization_tolerance: float = Field(default=0.02, gt=0.0, le=1.0)
    extra_headers: dict[str, str] = Field(default_factory=dict)
    endpoint_overrides: dict[str, str] = Field(default_factory=dict)


class ProviderGroup(StrictModel):
    active_profile: str
    profiles: dict[str, ProviderProfile]

    @field_validator("profiles")
    @classmethod
    def require_profile(cls, value: dict[str, ProviderProfile]) -> dict[str, ProviderProfile]:
        if not value:
            raise ValueError("at least one provider profile is required")
        return value


class ProvidersSettings(StrictModel):
    pause_all_remote: bool = True
    max_total_concurrency: int = Field(default=2, ge=1, le=16)
    vision: ProviderGroup
    embedding: ProviderGroup


class ContentAnalysisSettings(StrictModel):
    prompt: str = Field(min_length=64, max_length=32768)

    @field_validator("prompt", mode="before")
    @classmethod
    def normalize_prompt(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        return value.replace("\r\n", "\n").replace("\r", "\n").strip()


class ClusteringSettings(StrictModel):
    minimum_cluster_size: int = Field(default=8, ge=2, le=10000)
    minimum_samples: int = Field(default=4, ge=1, le=1000)
    metric: Literal["cosine", "euclidean"] = "cosine"


class LoggingSettings(StrictModel):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    max_bytes: int = Field(default=10_485_760, ge=65_536, le=1_073_741_824)
    backup_count: int = Field(default=5, ge=1, le=50)


class PrivacySettings(StrictModel):
    telemetry_enabled: Literal[False] = False
    remote_logging_enabled: Literal[False] = False
    auto_update_check: Literal[False] = False
    redact_absolute_paths: bool = True


class AppConfig(StrictModel):
    schema_version: Literal[5] = 5
    app: AppSettings
    paths: PathSettings
    ui: UiSettings
    preprocessing: PreprocessingSettings
    ingestion: IngestionSettings
    queue: QueueSettings
    providers: ProvidersSettings
    content_analysis: ContentAnalysisSettings
    clustering: ClusteringSettings
    logging: LoggingSettings
    privacy: PrivacySettings

    @field_validator("providers")
    @classmethod
    def active_profiles_exist(cls, value: ProvidersSettings) -> ProvidersSettings:
        for label, group in (("vision", value.vision), ("embedding", value.embedding)):
            if group.active_profile not in group.profiles:
                raise ValueError(f"{label}.active_profile does not exist in profiles")
        return value


RESTART_FIELDS = frozenset(
    {
        "paths.data_dir",
        "paths.database",
        "paths.cache_dir",
        "paths.log_dir",
        "queue.worker_concurrency",
    }
)
