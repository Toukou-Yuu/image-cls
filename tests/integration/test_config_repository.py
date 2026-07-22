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
    model.providers.vision.profiles["local_qwen"].api_key = "very-secret"
    assert config.save_model(model).saved
    redacted = config.snapshot().redacted_yaml_text
    assert "very-secret" not in redacted
    assert SECRET_PLACEHOLDER in redacted
    assert config.save_yaml(redacted).saved
    assert config.reload().providers.vision.profiles["local_qwen"].api_key == "very-secret"


def test_form_save_preserves_yaml_comments(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    config.ensure_exists()
    original = config.runtime_path.read_text(encoding="utf-8")
    config.runtime_path.write_text("# USER COMMENT\n" + original, encoding="utf-8")
    model = config.reload().model_copy(deep=True)
    model.ui.reduced_motion = True
    assert config.save_model(model).saved
    assert config.runtime_path.read_text(encoding="utf-8").startswith("# USER COMMENT")


def test_v1_config_migrates_roots_and_preserves_comments(
    project_root: Path, tmp_path: Path
) -> None:
    config = repository(project_root, tmp_path)
    source = (project_root / "config/default.yaml").read_text(encoding="utf-8")
    watched = tmp_path / "old-library"
    source = source.replace("schema_version: 5", "schema_version: 1")
    source = source.replace(
        "  watched_roots: []",
        f"  # OLD ROOT COMMENT\n  watched_roots:\n    - '{watched}'",
    )
    source = source.replace("\ningestion:\n", "\nlegacy_ingestion_removed:\n", 1)
    # v1 did not have ingestion; remove the renamed section through the next top-level key.
    prefix, remainder = source.split("\nlegacy_ingestion_removed:\n", 1)
    _discarded, suffix = remainder.split("\nqueue:\n", 1)
    config.runtime_path.parent.mkdir(parents=True)
    config.runtime_path.write_text(prefix + "\nqueue:\n" + suffix, encoding="utf-8")

    migrated = config.reload()

    assert migrated.schema_version == 5
    assert migrated.paths.watched_roots[0].path == str(watched)
    assert migrated.paths.watched_roots[0].recursive is True
    text = config.runtime_path.read_text(encoding="utf-8")
    assert "# OLD ROOT COMMENT" in text
    assert "ingestion:" in text
    assert config.runtime_path.with_suffix(".yaml.bak").exists()


def test_v2_config_selects_local_profiles_but_remains_paused(
    project_root: Path, tmp_path: Path
) -> None:
    config = repository(project_root, tmp_path)
    source = (project_root / "config/default.yaml").read_text(encoding="utf-8")
    source = source.replace("schema_version: 5", "schema_version: 2", 1)
    source = source.replace("active_profile: local_qwen", "active_profile: fake", 1)
    source = source.replace("active_profile: local_qwen_vl", "active_profile: fake", 1)
    config.runtime_path.parent.mkdir(parents=True)
    config.runtime_path.write_text(source, encoding="utf-8")

    migrated = config.reload()

    assert migrated.schema_version == 5
    assert migrated.providers.pause_all_remote
    assert migrated.providers.vision.active_profile == "local_qwen"
    assert migrated.providers.embedding.active_profile == "local_qwen_vl"


def test_v3_config_removes_simulation_profiles_and_adds_global_limit(
    project_root: Path, tmp_path: Path
) -> None:
    config = repository(project_root, tmp_path)
    source = (project_root / "config/default.yaml").read_text(encoding="utf-8")
    source = source.replace("schema_version: 5", "schema_version: 3", 1)
    source = source.replace(
        "  locale: zh_CN",
        "  locale: zh_CN\n  demo_mode: true\n  demo_seed: 42",
        1,
    )
    source = source.replace("active_profile: local_qwen", "active_profile: fake", 1)
    source = source.replace(
        "    profiles:\n      local_qwen:",
        "    profiles:\n      fake:\n        protocol: fake\n        base_url: ''\n"
        "        model: fake-vision\n      local_qwen:\n        protocol: openai_compatible",
        1,
    )
    source = source.replace("active_profile: local_qwen_vl", "active_profile: fake", 1)
    source = source.replace(
        "    profiles:\n      local_qwen_vl:",
        "    profiles:\n      fake:\n        protocol: fake\n        base_url: ''\n"
        "        model: fake-embedding\n      local_qwen_vl:\n        protocol: openai_compatible",
        1,
    )
    config.runtime_path.parent.mkdir(parents=True)
    config.runtime_path.write_text(source, encoding="utf-8")

    migrated = config.reload()

    assert migrated.schema_version == 5
    assert migrated.providers.max_total_concurrency == 2
    assert migrated.providers.vision.active_profile == "local_qwen"
    assert migrated.providers.embedding.active_profile == "local_qwen_vl"
    assert "fake" not in migrated.providers.vision.profiles
    text = config.runtime_path.read_text(encoding="utf-8")
    assert "demo_mode" not in text
    assert "protocol:" not in text


def test_v4_config_adds_v2_prompt_and_preserves_comments(
    project_root: Path,
    tmp_path: Path,
) -> None:
    config = repository(project_root, tmp_path)
    source = (project_root / "config/default.yaml").read_text(encoding="utf-8")
    source = source.replace("schema_version: 5", "schema_version: 4", 1)
    prefix, remainder = source.split("\ncontent_analysis:\n", 1)
    _discarded, suffix = remainder.split("\nclustering:\n", 1)
    config.runtime_path.parent.mkdir(parents=True)
    config.runtime_path.write_text(
        "# KEEP V4 COMMENT\n" + prefix + "\nclustering:\n" + suffix,
        encoding="utf-8",
    )

    migrated = config.reload()

    assert migrated.schema_version == 5
    assert "description 不是普通的图片摘要" in migrated.content_analysis.prompt
    saved = config.runtime_path.read_text(encoding="utf-8")
    assert saved.startswith("# KEEP V4 COMMENT")
    assert "content_analysis:" in saved
    assert "prompt: |-" in saved
    assert config.runtime_path.with_suffix(".yaml.bak").exists()


def test_prompt_save_preserves_literal_yaml_block(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    model = config.reload().model_copy(deep=True)
    model.content_analysis.prompt = ("新的内容分析规则。" * 12) + "\n第二段规则。"

    result = config.save_model(model)

    assert result.saved
    saved = config.runtime_path.read_text(encoding="utf-8")
    assert "prompt: |-" in saved
    assert config.reload().content_analysis.prompt.endswith("第二段规则。")


def test_advanced_yaml_can_change_prompt_without_special_route(
    project_root: Path,
    tmp_path: Path,
) -> None:
    config = repository(project_root, tmp_path)
    original = config.reload().content_analysis.prompt
    yaml_text = config.snapshot().yaml_text.replace(
        "你正在为本地图片检索与图像重建系统提取结构化视觉特征。",
        "你正在为本地图片检索与图像重建系统提取新版结构化视觉特征。",
        1,
    )

    result = config.save_yaml(yaml_text)

    assert result.saved
    assert config.current.content_analysis.prompt != original


def test_failed_v1_migration_leaves_source_unchanged(project_root: Path, tmp_path: Path) -> None:
    config = repository(project_root, tmp_path)
    payload = "# KEEP ME\nschema_version: 1\npaths:\n  watched_roots: invalid\n"
    config.runtime_path.parent.mkdir(parents=True)
    config.runtime_path.write_text(payload, encoding="utf-8")

    try:
        config.reload()
    except Exception:
        pass
    else:
        raise AssertionError("invalid migration must fail")

    assert config.runtime_path.read_text(encoding="utf-8") == payload
