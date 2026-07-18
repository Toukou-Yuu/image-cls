from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError
from ruamel.yaml import YAML

from image_index.application.config import AppConfig


def load_default(path: Path) -> dict[str, object]:
    with path.open("r", encoding="utf-8") as handle:
        return YAML(typ="safe").load(handle)


def test_default_config_is_valid(project_root: Path) -> None:
    config = AppConfig.model_validate(load_default(project_root / "config/default.yaml"))
    assert config.schema_version == 1
    assert config.app.locale == "zh_CN"
    assert config.providers.pause_all_remote is True
    assert config.privacy.telemetry_enabled is False


def test_active_provider_must_exist(project_root: Path) -> None:
    data = load_default(project_root / "config/default.yaml")
    providers = data["providers"]
    assert isinstance(providers, dict)
    vision = providers["vision"]
    assert isinstance(vision, dict)
    vision["active_profile"] = "missing"
    with pytest.raises(ValidationError):
        AppConfig.model_validate(data)
