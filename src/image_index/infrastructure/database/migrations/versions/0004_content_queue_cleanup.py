"""Clean obsolete simulation state and index the durable content queue.

Revision ID: 0004_content_queue_cleanup
Revises: 0003_content_features
"""

from alembic import op
from sqlalchemy import inspect, text

revision = "0004_content_queue_cleanup"
down_revision = "0003_content_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    connection = op.get_bind()
    fake_runs = """
        SELECT id FROM model_runs
        WHERE lower(provider_profile) = 'fake'
           OR lower(model) LIKE 'fake%'
    """
    connection.execute(text(f"DELETE FROM features WHERE model_run_id IN ({fake_runs})"))
    connection.execute(text(f"DELETE FROM model_runs WHERE id IN ({fake_runs})"))
    connection.execute(text("DELETE FROM jobs WHERE task_type = 'demo_projection'"))

    connection.execute(
        text(
            "UPDATE features SET model_run_id = NULL WHERE model_run_id IN "
            "(SELECT id FROM model_runs WHERE status = 'RUNNING')"
        )
    )
    connection.execute(text("DELETE FROM model_runs WHERE status = 'RUNNING'"))
    connection.execute(
        text(
            "UPDATE jobs SET state = 'RETRY_PENDING', progress = 0.0, "
            "error_type = 'APP_RESTART_RECOVERY', "
            "error_message = '任务将在当前特征空间恢复', next_attempt_at = NULL "
            "WHERE task_type = 'content_analysis' "
            "AND state NOT IN ('COMPLETED', 'FAILED', 'CANCELLED', 'RETRY_PENDING', 'DISCOVERED')"
        )
    )

    indexes = {index["name"] for index in inspect(connection).get_indexes("jobs")}
    if "ix_jobs_content_schedule" not in indexes:
        op.create_index(
            "ix_jobs_content_schedule",
            "jobs",
            ["task_type", "feature_version", "state", "next_attempt_at"],
        )


def downgrade() -> None:
    indexes = {index["name"] for index in inspect(op.get_bind()).get_indexes("jobs")}
    if "ix_jobs_content_schedule" in indexes:
        op.drop_index("ix_jobs_content_schedule", table_name="jobs")
