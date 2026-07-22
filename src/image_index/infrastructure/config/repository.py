# pyright: reportUnknownVariableType=false, reportUnknownMemberType=false
from __future__ import annotations

import os
import shutil
import tempfile
from collections.abc import Mapping, MutableMapping
from io import StringIO
from pathlib import Path
from typing import Any, cast
from uuid import NAMESPACE_URL, uuid5

from pydantic import ValidationError
from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError
from ruamel.yaml.scalarstring import LiteralScalarString

from image_index.application.config import RESTART_FIELDS, AppConfig
from image_index.application.dto import ConfigIssue, ConfigSnapshot, SaveConfigResult

SECRET_PLACEHOLDER = "__KEEP_EXISTING_SECRET__"


class ConfigLoadError(RuntimeError):
    def __init__(self, issues: tuple[ConfigIssue, ...]) -> None:
        super().__init__("Configuration is invalid")
        self.issues = issues


def _issues_from_validation(error: ValidationError) -> tuple[ConfigIssue, ...]:
    return tuple(
        ConfigIssue(field=".".join(str(part) for part in issue["loc"]), message=issue["msg"])
        for issue in error.errors()
    )


def _deep_get(mapping: Mapping[str, Any], dotted: str) -> Any:
    value: Any = mapping
    for part in dotted.split("."):
        if not isinstance(value, Mapping):
            return None
        value = value.get(part)
    return value


def _deep_merge(target: Any, source: Any) -> Any:
    if isinstance(target, MutableMapping) and isinstance(source, Mapping):
        for key, value in source.items():
            if key in target and isinstance(target[key], Mapping) and isinstance(value, Mapping):
                _deep_merge(target[key], value)
            else:
                target[key] = value
        return target
    return source


def _deep_fill(target: Any, defaults: Any) -> Any:
    if isinstance(target, MutableMapping) and isinstance(defaults, Mapping):
        for key, value in defaults.items():
            if key not in target:
                target[key] = value
            elif isinstance(target[key], MutableMapping) and isinstance(value, Mapping):
                _deep_fill(target[key], value)
    return target


def _root_id(path: str) -> str:
    normalized = os.path.normcase(os.path.normpath(str(Path(path).resolve(strict=False))))
    return str(uuid5(NAMESPACE_URL, f"image-index-root:{normalized}"))


class ConfigFileRepository:
    def __init__(self, template_path: Path, runtime_path: Path) -> None:
        self.template_path = template_path
        self.runtime_path = runtime_path
        self._yaml = YAML(typ="rt")
        self._yaml.preserve_quotes = True
        self._current: AppConfig | None = None

    @property
    def current(self) -> AppConfig:
        if self._current is None:
            self.reload()
        return cast(AppConfig, self._current)

    def ensure_exists(self) -> None:
        self.runtime_path.parent.mkdir(parents=True, exist_ok=True)
        if not self.runtime_path.exists():
            shutil.copy2(self.template_path, self.runtime_path)

    def _load_document(self, text: str) -> Any:
        try:
            document = self._yaml.load(text)
        except YAMLError as error:
            mark = getattr(error, "problem_mark", None)
            field = f"line {mark.line + 1}" if mark is not None else "yaml"
            raise ConfigLoadError((ConfigIssue(field=field, message=str(error)),)) from error
        if not isinstance(document, Mapping):
            raise ConfigLoadError((ConfigIssue(field="yaml", message="root must be a mapping"),))
        return document

    def _validate(self, document: Any) -> AppConfig:
        try:
            return AppConfig.model_validate(document)
        except ValidationError as error:
            raise ConfigLoadError(_issues_from_validation(error)) from error

    def _migrate_document(self, document: Any) -> tuple[Any, bool]:
        version = document.get("schema_version") if isinstance(document, Mapping) else None
        if version == 5:
            return document, False
        if version not in {1, 2, 3, 4} or not isinstance(document, MutableMapping):
            raise ConfigLoadError(
                (ConfigIssue(field="schema_version", message=f"unsupported version: {version}"),)
            )
        if version == 1:
            paths = document.get("paths")
            if not isinstance(paths, MutableMapping):
                raise ConfigLoadError((ConfigIssue(field="paths", message="must be a mapping"),))
            roots_value: Any = paths.get("watched_roots", [])
            if not isinstance(roots_value, list):
                raise ConfigLoadError(
                    (ConfigIssue(field="paths.watched_roots", message="must be a list"),)
                )
            roots = cast(list[Any], roots_value)
            paths["watched_roots"] = [
                {
                    "id": _root_id(str(path)),
                    "path": str(Path(str(path)).resolve(strict=False)),
                    "enabled": True,
                    "recursive": True,
                    "follow_links": False,
                }
                for path in roots
            ]
        document["schema_version"] = 5
        template = self._load_document(self.template_path.read_text(encoding="utf-8"))
        _deep_fill(document, template)
        app = document.get("app")
        if isinstance(app, MutableMapping):
            app.pop("demo_mode", None)
            app.pop("demo_seed", None)
        providers = document.get("providers")
        if isinstance(providers, MutableMapping):
            for kind, fallback in (
                ("vision", "local_qwen"),
                ("embedding", "local_qwen_vl"),
            ):
                group = providers.get(kind)
                if not isinstance(group, MutableMapping):
                    continue
                profiles = group.get("profiles")
                if isinstance(profiles, MutableMapping):
                    profiles.pop("fake", None)
                    for profile in profiles.values():
                        if isinstance(profile, MutableMapping):
                            profile.pop("protocol", None)
                if group.get("active_profile") == "fake":
                    group["active_profile"] = fallback
        return document, True

    def reload(self) -> AppConfig:
        self.ensure_exists()
        text = self.runtime_path.read_text(encoding="utf-8")
        document, migrated = self._migrate_document(self._load_document(text))
        config = self._validate(document)
        if migrated:
            self._atomic_write(self._dump(document))
        self._current = config
        return config

    def _dump(self, document: Any) -> str:
        output = StringIO()
        self._yaml.dump(document, output)
        return output.getvalue()

    @staticmethod
    def _redact_secrets(document: Any) -> None:
        providers = document.get("providers", {}) if isinstance(document, Mapping) else {}
        for provider_kind in ("vision", "embedding"):
            group = providers.get(provider_kind, {})
            profiles = group.get("profiles", {}) if isinstance(group, Mapping) else {}
            for profile in profiles.values():
                if isinstance(profile, MutableMapping) and profile.get("api_key"):
                    profile["api_key"] = SECRET_PLACEHOLDER

    def _restore_secret_placeholders(self, document: Any) -> None:
        if self._current is None:
            return
        current = self._current.model_dump(mode="python")
        providers = document.get("providers", {}) if isinstance(document, Mapping) else {}
        for provider_kind in ("vision", "embedding"):
            group = providers.get(provider_kind, {})
            profiles = group.get("profiles", {}) if isinstance(group, Mapping) else {}
            for profile_name, profile in profiles.items():
                if (
                    not isinstance(profile, MutableMapping)
                    or profile.get("api_key") != SECRET_PLACEHOLDER
                ):
                    continue
                old_key = _deep_get(
                    current,
                    f"providers.{provider_kind}.profiles.{profile_name}.api_key",
                )
                profile["api_key"] = old_key or ""

    def snapshot(self) -> ConfigSnapshot:
        self.ensure_exists()
        if self._current is None:
            self.reload()
        text = self.runtime_path.read_text(encoding="utf-8")
        redacted_document = self._load_document(text)
        self._redact_secrets(redacted_document)
        return ConfigSnapshot(
            path=self.runtime_path,
            yaml_text=text,
            redacted_yaml_text=self._dump(redacted_document),
        )

    def _restart_required(self, new_config: AppConfig) -> bool:
        if self._current is None:
            return False
        previous = self._current.model_dump(mode="python")
        updated = new_config.model_dump(mode="python")
        return any(
            _deep_get(previous, field) != _deep_get(updated, field) for field in RESTART_FIELDS
        )

    def save_yaml(self, yaml_text: str) -> SaveConfigResult:
        try:
            document = self._load_document(yaml_text)
            document, _migrated = self._migrate_document(document)
            self._restore_secret_placeholders(document)
            new_config = self._validate(document)
        except ConfigLoadError as error:
            return SaveConfigResult(saved=False, issues=error.issues)
        restart_required = self._restart_required(new_config)
        content_analysis = document.get("content_analysis")
        if isinstance(content_analysis, MutableMapping):
            content_analysis["prompt"] = LiteralScalarString(new_config.content_analysis.prompt)
        canonical_text = self._dump(document)
        self._atomic_write(canonical_text)
        self._current = new_config
        return SaveConfigResult(saved=True, restart_required=restart_required)

    def save_model(self, config: AppConfig) -> SaveConfigResult:
        self.ensure_exists()
        current_document = self._load_document(self.runtime_path.read_text(encoding="utf-8"))
        merged = _deep_merge(current_document, config.model_dump(mode="python"))
        return self.save_yaml(self._dump(merged))

    def _atomic_write(self, text: str) -> None:
        self.runtime_path.parent.mkdir(parents=True, exist_ok=True)
        backup = self.runtime_path.with_suffix(self.runtime_path.suffix + ".bak")
        if self.runtime_path.exists():
            shutil.copy2(self.runtime_path, backup)
        file_descriptor, temp_name = tempfile.mkstemp(
            prefix=f".{self.runtime_path.name}.",
            suffix=".tmp",
            dir=self.runtime_path.parent,
        )
        try:
            with os.fdopen(file_descriptor, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temp_name, self.runtime_path)
        finally:
            temp_path = Path(temp_name)
            if temp_path.exists():
                temp_path.unlink()
