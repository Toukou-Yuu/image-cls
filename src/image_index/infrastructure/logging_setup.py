from __future__ import annotations

import json
import logging
import re
from datetime import UTC, datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

_SECRET_PATTERN = re.compile(r"(?i)(authorization|api[_-]?key)([\"' :=]+)(bearer\s+)?[^\s,}\"]+")
_WINDOWS_PATH_PATTERN = re.compile(r"(?i)\b[A-Z]:\\(?:[^\s\"']+\\)*[^\s\"']*")


def redact_text(value: str) -> str:
    value = _SECRET_PATTERN.sub(r"\1\2<redacted>", value)
    return _WINDOWS_PATH_PATTERN.sub("<redacted-path>", value)


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
        }
        for key in ("job_id", "image_id", "provider", "model", "stage"):
            value = getattr(record, key, None)
            if value is not None:
                payload[key] = redact_text(str(value))
        if record.exc_info:
            payload["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(
    log_dir: Path,
    *,
    level: str,
    max_bytes: int,
    backup_count: int,
) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        log_dir / "image-index.jsonl",
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(level)
