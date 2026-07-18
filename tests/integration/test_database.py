from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from image_index.domain.jobs import JobSnapshot, JobState, make_idempotency_key
from image_index.infrastructure.database import (
    DatabaseStartupError,
    SqlAlchemyJobRepository,
    initialize_database,
)

EXPECTED_TABLES = {
    "images",
    "image_locations",
    "jobs",
    "model_runs",
    "features",
    "categories",
    "memberships",
    "feedback_events",
}


@pytest.mark.integration
def test_migration_is_repeatable_and_enables_pragmas(project_root: Path, tmp_path: Path) -> None:
    database_path = tmp_path / "db.sqlite3"
    first = initialize_database(project_root, database_path)
    assert set(inspect(first.engine).get_table_names()) >= EXPECTED_TABLES
    with first.engine.connect() as connection:
        assert connection.execute(text("PRAGMA foreign_keys")).scalar_one() == 1
        assert connection.execute(text("PRAGMA journal_mode")).scalar_one().lower() == "wal"
    first.engine.dispose()

    second = initialize_database(project_root, database_path)
    assert set(inspect(second.engine).get_table_names()) >= EXPECTED_TABLES
    second.engine.dispose()


@pytest.mark.integration
def test_job_repository_is_idempotent_and_recovers(project_root: Path, tmp_path: Path) -> None:
    runtime = initialize_database(project_root, tmp_path / "jobs.sqlite3")
    repository = SqlAlchemyJobRepository(runtime.session_factory)
    key = make_idempotency_key("image-1", "content", "v1")
    first = repository.create_or_get(JobSnapshot(image_id="image-1", idempotency_key=key))
    second = repository.create_or_get(JobSnapshot(image_id="image-1", idempotency_key=key))
    assert first.id == second.id
    repository.transition(str(first.id), JobState.STABILIZING)
    recovered = repository.recover_incomplete()
    assert recovered[0].state is JobState.RETRY_PENDING
    runtime.engine.dispose()


@pytest.mark.integration
def test_unknown_newer_database_version_is_rejected(project_root: Path, tmp_path: Path) -> None:
    database_path = tmp_path / "newer.sqlite3"
    runtime = initialize_database(project_root, database_path)
    runtime.engine.dispose()
    with sqlite3.connect(database_path) as connection:
        connection.execute("UPDATE alembic_version SET version_num='9999_future'")
    with pytest.raises(DatabaseStartupError, match="9999_future"):
        initialize_database(project_root, database_path)


@pytest.mark.integration
def test_corrupt_database_is_not_overwritten(project_root: Path, tmp_path: Path) -> None:
    database_path = tmp_path / "broken.sqlite3"
    payload = b"definitely not sqlite"
    database_path.write_bytes(payload)
    with pytest.raises(DatabaseStartupError):
        initialize_database(project_root, database_path)
    assert database_path.read_bytes() == payload
