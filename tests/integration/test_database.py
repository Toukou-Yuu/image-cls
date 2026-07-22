from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import inspect, text

from image_index.application.dto import StoredFeature
from image_index.application.features import encode_float32
from image_index.domain.ingestion import ArtifactDescriptor, FileObservation, ImageProbeResult
from image_index.domain.jobs import JobSnapshot, JobState, make_idempotency_key
from image_index.infrastructure.database import (
    DatabaseStartupError,
    SqlAlchemyCatalogRepository,
    SqlAlchemyFeatureRepository,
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
    "image_artifacts",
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
def test_v4_migration_removes_simulation_and_recovers_content_jobs(
    project_root: Path, tmp_path: Path
) -> None:
    database_path = tmp_path / "cleanup.sqlite3"
    runtime = initialize_database(project_root, database_path)
    with runtime.engine.begin() as connection:
        connection.execute(
            text(
                "INSERT INTO images "
                "(id, fingerprint, media_type, byte_size, created_at, updated_at) "
                "VALUES ('image-1', 'fingerprint-1', 'image/png', 4, CURRENT_TIMESTAMP, "
                "CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO jobs "
                "(id, image_id, task_type, feature_version, idempotency_key, state, progress, "
                "attempt_count, max_attempts, created_at, updated_at) VALUES "
                "('demo-job', NULL, 'demo_projection', 'old', 'demo-key', 'DISCOVERED', 0, 0, 3, "
                "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP), "
                "('content-job', 'image-1', 'content_analysis', 'space', 'content-key', "
                "'ANNOTATING', 0.2, 1, 6, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO model_runs "
                "(id, job_id, provider_kind, provider_profile, model, status, started_at) VALUES "
                "('fake-run', 'demo-job', 'vision', 'fake', 'fake-vision', 'COMPLETED', "
                "CURRENT_TIMESTAMP), "
                "('stale-run', 'content-job', 'vision', 'local_qwen', 'real-model', 'RUNNING', "
                "CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(
            text(
                "INSERT INTO features "
                "(id, image_id, model_run_id, kind, version, space_key, payload_json, created_at) "
                "VALUES ('fake-feature', 'image-1', 'fake-run', 'content_annotation', "
                "'fake-space', "
                "'fake-space', '{}', CURRENT_TIMESTAMP), "
                "('real-feature', 'image-1', 'stale-run', 'content_annotation', 'real-space', "
                "'real-space', '{}', CURRENT_TIMESTAMP)"
            )
        )
        connection.execute(text("UPDATE alembic_version SET version_num = '0003_content_features'"))
    runtime.engine.dispose()

    migrated = initialize_database(project_root, database_path)
    with migrated.engine.connect() as connection:
        assert (
            connection.execute(text("SELECT COUNT(*) FROM jobs WHERE id = 'demo-job'")).scalar_one()
            == 0
        )
        assert (
            connection.execute(text("SELECT state FROM jobs WHERE id = 'content-job'")).scalar_one()
            == "RETRY_PENDING"
        )
        assert connection.execute(text("SELECT COUNT(*) FROM model_runs")).scalar_one() == 0
        assert (
            connection.execute(
                text("SELECT COUNT(*) FROM features WHERE id = 'fake-feature'")
            ).scalar_one()
            == 0
        )
        assert (
            connection.execute(
                text("SELECT model_run_id FROM features WHERE id = 'real-feature'")
            ).scalar_one()
            is None
        )
    migrated.engine.dispose()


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
def test_feature_repository_keeps_spaces_separate(project_root: Path, tmp_path: Path) -> None:
    runtime = initialize_database(project_root, tmp_path / "features.sqlite3")
    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    root = tmp_path / "library"
    path = root / "image.png"
    observation = FileObservation(
        root_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        root_path=root,
        absolute_path=path,
        relative_path=path.name,
        byte_size=10,
        modified_ns=20,
        file_identity="feature-test",
    )
    image_id = catalog.upsert_ingested(
        observation,
        ImageProbeResult(
            media_type="image/png",
            width=1,
            height=1,
            frame_count=1,
            has_alpha=False,
            quick_fingerprint="quick-feature",
            content_hash="full-feature",
        ),
    )
    repository = SqlAlchemyFeatureRepository(runtime.session_factory)
    repository.save(
        StoredFeature(
            image_id=image_id,
            kind="content_embedding",
            space_key="space-a",
            vector_blob=encode_float32((1.0, 0.0)),
            dimension=2,
            dtype="float32",
            l2_norm=1.0,
        )
    )
    repository.save(
        StoredFeature(
            image_id=image_id,
            kind="content_embedding",
            space_key="space-b",
            vector_blob=encode_float32((0.0, 1.0)),
            dimension=2,
            dtype="float32",
            l2_norm=1.0,
        )
    )
    assert len(repository.list_vectors("content_embedding", "space-a")) == 1
    assert len(repository.list_vectors("content_embedding", "space-b")) == 1
    assert repository.get(image_id, "content_embedding", "missing") is None
    repository.save(
        StoredFeature(
            image_id=image_id,
            kind="content_annotation",
            space_key="annotation-old",
            payload={"description": "旧版标注"},
        )
    )
    repository.save(
        StoredFeature(
            image_id=image_id,
            kind="content_annotation",
            space_key="annotation-new",
            payload={"description": "新版标注"},
        )
    )
    preferred = repository.get_many_preferred(
        [image_id], "content_annotation", "annotation-new"
    )
    fallback = repository.get_many_preferred(
        [image_id], "content_annotation", "annotation-pending"
    )
    assert preferred[image_id].payload == {"description": "新版标注"}
    assert fallback[image_id].payload in (
        {"description": "旧版标注"},
        {"description": "新版标注"},
    )
    runtime.engine.dispose()


@pytest.mark.integration
def test_catalog_deduplicates_content_and_restores_moved_location(
    project_root: Path, tmp_path: Path
) -> None:
    runtime = initialize_database(project_root, tmp_path / "catalog.sqlite3")
    repository = SqlAlchemyCatalogRepository(runtime.session_factory)
    root = tmp_path / "library"
    first_path = root / "first.png"
    moved_path = root / "moved.png"
    first = FileObservation(
        root_id="aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa",
        root_path=root,
        absolute_path=first_path,
        relative_path="first.png",
        byte_size=100,
        modified_ns=200,
        file_identity="volume:file",
    )
    result = ImageProbeResult(
        media_type="image/png",
        width=10,
        height=20,
        frame_count=1,
        has_alpha=True,
        quick_fingerprint="quick",
        content_hash="full",
        artifacts=(
            ArtifactDescriptor(
                kind="thumbnail",
                variant="256",
                cache_version="thumb-v1",
                relative_path="preprocess/thumb.png",
                width=10,
                height=20,
                byte_size=50,
                content_hash="artifact",
            ),
        ),
    )
    image_id = repository.upsert_ingested(first, result)
    repository.mark_offline(first.root_id, first_path)
    moved = FileObservation(
        root_id=first.root_id,
        root_path=root,
        absolute_path=moved_path,
        relative_path="moved.png",
        byte_size=100,
        modified_ns=200,
        file_identity="volume:file",
    )

    assert repository.restore_unchanged(moved)
    catalog = repository.list_catalog()
    assert len(catalog) == 1
    assert catalog[0].image_id == image_id
    assert catalog[0].absolute_path == str(moved_path)
    assert catalog[0].thumbnail_url == "image://thumb/preprocess/thumb.png"

    duplicate_path = root / "duplicate.png"
    duplicate = FileObservation(
        root_id=first.root_id,
        root_path=root,
        absolute_path=duplicate_path,
        relative_path="duplicate.png",
        byte_size=100,
        modified_ns=201,
        file_identity="volume:duplicate",
    )
    assert repository.upsert_ingested(duplicate, result) == image_id
    catalog = repository.list_catalog()
    summary = repository.summary()
    assert len(catalog) == 2
    assert len({item.location_id for item in catalog}) == 2
    assert {item.image_id for item in catalog} == {image_id}
    assert summary.online_locations == 2
    assert summary.unique_images == 1
    assert summary.duplicate_locations == 1
    assert repository.list_catalog(limit=1, offset=0)[0].location_id != (
        repository.list_catalog(limit=1, offset=1)[0].location_id
    )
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


@pytest.mark.integration
def test_legacy_phase0_database_upgrades_without_losing_rows(
    project_root: Path, tmp_path: Path
) -> None:
    database_path = tmp_path / "legacy.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.executescript(
            """
            CREATE TABLE alembic_version (version_num VARCHAR(32) NOT NULL PRIMARY KEY);
            INSERT INTO alembic_version VALUES ('0001_phase0');
            CREATE TABLE images (
                id VARCHAR(36) PRIMARY KEY,
                fingerprint VARCHAR(128) NOT NULL UNIQUE,
                media_type VARCHAR(128) NOT NULL,
                width INTEGER,
                height INTEGER,
                frame_count INTEGER NOT NULL,
                byte_size INTEGER NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            CREATE TABLE image_locations (
                id VARCHAR(36) PRIMARY KEY,
                image_id VARCHAR(36) NOT NULL,
                root_path TEXT NOT NULL,
                absolute_path TEXT NOT NULL UNIQUE,
                is_online BOOLEAN NOT NULL,
                last_seen_at DATETIME NOT NULL,
                FOREIGN KEY(image_id) REFERENCES images(id) ON DELETE CASCADE
            );
            INSERT INTO images VALUES (
                'image-1', 'legacy-hash', 'image/png', 10, 20, 1, 100,
                CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
            );
            INSERT INTO image_locations VALUES (
                'location-1', 'image-1', 'C:\\library',
                'C:\\library\\one.png', 1, CURRENT_TIMESTAMP
            );
            """
        )

    runtime = initialize_database(project_root, database_path)
    inspector = inspect(runtime.engine)
    image_columns = {column["name"] for column in inspector.get_columns("images")}
    location_columns = {column["name"] for column in inspector.get_columns("image_locations")}
    with runtime.engine.connect() as connection:
        assert connection.execute(text("SELECT COUNT(*) FROM images")).scalar_one() == 1
        assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == (
            "0004_content_queue_cleanup"
        )
    assert {"quick_fingerprint", "content_hash", "preprocess_version"} <= image_columns
    assert {"root_id", "relative_path", "offline_since"} <= location_columns
    assert "image_artifacts" in inspector.get_table_names()
    assert database_path.with_suffix(".sqlite3.migration.bak").exists()
    runtime.engine.dispose()
