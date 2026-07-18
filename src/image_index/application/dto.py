from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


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
