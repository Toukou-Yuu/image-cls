"""Add ingestion metadata and cached artifacts.

Revision ID: 0002_ingestion
Revises: 0001_phase0
"""

from alembic import op
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    inspect,
)

revision = "0002_ingestion"
down_revision = "0001_phase0"
branch_labels = None
depends_on = None


def _columns(table: str) -> set[str]:
    return {column["name"] for column in inspect(op.get_bind()).get_columns(table)}


def upgrade() -> None:
    image_columns = _columns("images")
    with op.batch_alter_table("images") as batch:
        if "quick_fingerprint" not in image_columns:
            batch.add_column(Column("quick_fingerprint", String(128), nullable=True))
        if "content_hash" not in image_columns:
            batch.add_column(Column("content_hash", String(128), nullable=True))
        if "preprocess_version" not in image_columns:
            batch.add_column(Column("preprocess_version", String(128), nullable=True))

    location_columns = _columns("image_locations")
    with op.batch_alter_table("image_locations") as batch:
        additions = {
            "root_id": Column("root_id", String(36), nullable=True),
            "relative_path": Column("relative_path", Text, nullable=True),
            "byte_size": Column("byte_size", Integer, nullable=True),
            "modified_ns": Column("modified_ns", Integer, nullable=True),
            "file_identity": Column("file_identity", String(128), nullable=True),
            "offline_since": Column("offline_since", DateTime(timezone=True), nullable=True),
        }
        for name, column in additions.items():
            if name not in location_columns:
                batch.add_column(column)

    inspector = inspect(op.get_bind())
    if "image_artifacts" not in inspector.get_table_names():
        op.create_table(
            "image_artifacts",
            Column("id", String(36), primary_key=True),
            Column(
                "image_id",
                String(36),
                ForeignKey("images.id", ondelete="CASCADE"),
                nullable=False,
            ),
            Column("kind", String(64), nullable=False),
            Column("variant", String(64), nullable=False),
            Column("cache_version", String(128), nullable=False),
            Column("relative_path", Text, nullable=False),
            Column("width", Integer, nullable=False),
            Column("height", Integer, nullable=False),
            Column("byte_size", Integer, nullable=False),
            Column("content_hash", String(128), nullable=False),
            Column("created_at", DateTime(timezone=True), nullable=False),
            UniqueConstraint(
                "image_id",
                "kind",
                "variant",
                "cache_version",
                name="uq_image_artifact_version",
            ),
        )
    existing_indexes = {index["name"] for index in inspect(op.get_bind()).get_indexes("images")}
    if "ix_images_quick_fingerprint" not in existing_indexes:
        op.create_index("ix_images_quick_fingerprint", "images", ["quick_fingerprint"])
    if "ix_images_content_hash" not in existing_indexes:
        op.create_index("ix_images_content_hash", "images", ["content_hash"])
    location_indexes = {
        index["name"] for index in inspect(op.get_bind()).get_indexes("image_locations")
    }
    if "ix_image_locations_root_id" not in location_indexes:
        op.create_index("ix_image_locations_root_id", "image_locations", ["root_id"])
    if "ix_image_locations_file_identity" not in location_indexes:
        op.create_index("ix_image_locations_file_identity", "image_locations", ["file_identity"])
    artifact_indexes = {
        index["name"] for index in inspect(op.get_bind()).get_indexes("image_artifacts")
    }
    if "ix_image_artifacts_image_id" not in artifact_indexes:
        op.create_index("ix_image_artifacts_image_id", "image_artifacts", ["image_id"])


def downgrade() -> None:
    op.drop_table("image_artifacts")
    with op.batch_alter_table("image_locations") as batch:
        for name in (
            "offline_since",
            "file_identity",
            "modified_ns",
            "byte_size",
            "relative_path",
            "root_id",
        ):
            batch.drop_column(name)
    with op.batch_alter_table("images") as batch:
        batch.drop_column("preprocess_version")
        batch.drop_column("content_hash")
        batch.drop_column("quick_fingerprint")
