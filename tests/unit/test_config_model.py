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
    assert config.schema_version == 2
    assert config.app.locale == "zh_CN"
    assert config.providers.pause_all_remote is True
    assert config.privacy.telemetry_enabled is False
    assert config.ui.content_gallery_density == "comfortable"
    assert config.ui.catalog_page_size == 256


def test_active_provider_must_exist(project_root: Path) -> None:
    data = load_default(project_root / "config/default.yaml")
    providers = data["providers"]
    assert isinstance(providers, dict)
    vision = providers["vision"]
    assert isinstance(vision, dict)
    vision["active_profile"] = "missing"
    with pytest.raises(ValidationError):
        AppConfig.model_validate(data)


def test_duplicate_and_nested_watch_roots_are_rejected(project_root: Path, tmp_path: Path) -> None:
    data = load_default(project_root / "config/default.yaml")
    root = tmp_path / "library"
    child = root / "nested"
    data["paths"]["watched_roots"] = [
        {
            "id": "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
            "path": str(root),
            "enabled": True,
            "recursive": True,
            "follow_links": False,
        },
        {
            "id": "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb",
            "path": str(child),
            "enabled": True,
            "recursive": True,
            "follow_links": False,
        },
    ]
    with pytest.raises(ValidationError, match="watch roots overlap"):
        AppConfig.model_validate(data)
