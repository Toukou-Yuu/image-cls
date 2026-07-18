from __future__ import annotations

from pathlib import Path

from image_index.infrastructure.config.repository import (
    SECRET_PLACEHOLDER,
    ConfigFileRepository,
)


def repository(project_root: Path, tmp_path: Path) -> ConfigFileRepository:
    return ConfigFileRepository(
        project_root / "config/default.yaml",
        tmp_path / "user-data/config.yaml",
    )


def test_first_run_copy_and_atomic_backup(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    config.ensure_exists()
    original = config.runtime_path.read_text(encoding="utf-8")
    model = config.reload().model_copy(deep=True)
    model.app.locale = "zh_TEST"
    result = config.save_model(model)
    assert result.saved
    assert config.runtime_path.with_suffix(".yaml.bak").read_text(encoding="utf-8") == original
    assert config.reload().app.locale == "zh_TEST"


def test_invalid_yaml_never_overwrites_last_valid_file(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    config.reload()
    before = config.runtime_path.read_text(encoding="utf-8")
    result = config.save_yaml("schema_version: [broken")
    assert not result.saved
    assert result.issues
    assert config.runtime_path.read_text(encoding="utf-8") == before


def test_redacted_secret_placeholder_preserves_key(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    model = config.reload().model_copy(deep=True)
    model.providers.vision.profiles["fake"].api_key = "very-secret"
    assert config.save_model(model).saved
    redacted = config.snapshot().redacted_yaml_text
    assert "very-secret" not in redacted
    assert SECRET_PLACEHOLDER in redacted
    assert config.save_yaml(redacted).saved
    assert config.reload().providers.vision.profiles["fake"].api_key == "very-secret"


def test_form_save_preserves_yaml_comments(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    config.ensure_exists()
    original = config.runtime_path.read_text(encoding="utf-8")
    config.runtime_path.write_text("# USER COMMENT\n" + original, encoding="utf-8")
    model = config.reload().model_copy(deep=True)
    model.ui.reduced_motion = True
    assert config.save_model(model).saved
    assert config.runtime_path.read_text(encoding="utf-8").startswith("# USER COMMENT")
