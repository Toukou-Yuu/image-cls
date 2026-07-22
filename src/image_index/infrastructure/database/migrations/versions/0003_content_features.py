"""Add content feature-space metadata and vector lookup index.

Revision ID: 0003_content_features
Revises: 0002_ingestion
"""

from alembic import op
from sqlalchemy import Column, Float, Integer, String, inspect

from image_index.infrastructure.database.models import Base

revision = "0003_content_features"
down_revision = "0002_ingestion"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Some early phase-0 databases were stamped after creating only ingestion tables.
    # Recreate any missing phase-0 tables before extending the feature table.
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)
    columns = {column["name"] for column in inspect(op.get_bind()).get_columns("features")}
    with op.batch_alter_table("features") as batch:
        if "space_key" not in columns:
            batch.add_column(Column("space_key", String(128), nullable=True))
        if "dimension" not in columns:
            batch.add_column(Column("dimension", Integer, nullable=True))
        if "dtype" not in columns:
            batch.add_column(Column("dtype", String(32), nullable=True))
        if "l2_norm" not in columns:
            batch.add_column(Column("l2_norm", Float, nullable=True))
    indexes = {index["name"] for index in inspect(op.get_bind()).get_indexes("features")}
    if "ix_features_space_key" not in indexes:
        op.create_index("ix_features_space_key", "features", ["space_key"])
    if "ix_features_kind_space" not in indexes:
        op.create_index("ix_features_kind_space", "features", ["kind", "space_key"])
    run_columns = {column["name"] for column in inspect(op.get_bind()).get_columns("model_runs")}
    with op.batch_alter_table("model_runs") as batch:
        if "latency_ms" not in run_columns:
            batch.add_column(Column("latency_ms", Float, nullable=True))
        if "error_type" not in run_columns:
            batch.add_column(Column("error_type", String(128), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("model_runs") as batch:
        batch.drop_column("error_type")
        batch.drop_column("latency_ms")
    op.drop_index("ix_features_kind_space", table_name="features")
    op.drop_index("ix_features_space_key", table_name="features")
    with op.batch_alter_table("features") as batch:
        batch.drop_column("l2_norm")
        batch.drop_column("dtype")
        batch.drop_column("dimension")
        batch.drop_column("space_key")
