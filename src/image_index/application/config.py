from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class AppSettings(StrictModel):
    locale: str = "zh_CN"
    demo_mode: bool = True
    demo_seed: int = 20260718


class PathSettings(StrictModel):
    data_dir: str = "./user-data"
    database: str = "./user-data/image-index.sqlite3"
    cache_dir: str = "./user-data/cache"
    log_dir: str = "./user-data/logs"
    watched_roots: list[str] = Field(default_factory=list)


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
    preview_mode: Literal["original", "grayscale", "one_bit"] = "original"
    metrics_refresh_ms: int = Field(default=1000, ge=250, le=10000)


class PreprocessingSettings(StrictModel):
    max_edge: int = Field(default=2048, ge=256, le=16384)
    jpeg_quality: int = Field(default=88, ge=1, le=100)
    animated_frame_limit: int = Field(default=12, ge=1, le=120)
    long_image_slice_ratio: float = Field(default=3.0, ge=1.0, le=20.0)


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
    protocol: Literal["fake", "openai_compatible"] = "openai_compatible"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout_seconds: float = Field(default=30.0, gt=0.0, le=600.0)
    extra_headers: dict[str, str] = Field(default_factory=dict)
    endpoint_overrides: dict[str, str] = Field(default_factory=dict)


class ProviderGroup(StrictModel):
    active_profile: str = "fake"
    profiles: dict[str, ProviderProfile]

    @field_validator("profiles")
    @classmethod
    def require_profile(cls, value: dict[str, ProviderProfile]) -> dict[str, ProviderProfile]:
        if not value:
            raise ValueError("at least one provider profile is required")
        return value


class ProvidersSettings(StrictModel):
    pause_all_remote: bool = True
    vision: ProviderGroup
    embedding: ProviderGroup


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
    schema_version: Literal[1] = 1
    app: AppSettings
    paths: PathSettings
    ui: UiSettings
    preprocessing: PreprocessingSettings
    queue: QueueSettings
    providers: ProvidersSettings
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
