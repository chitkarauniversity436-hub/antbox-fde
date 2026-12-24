"""Initial AntBox FDE schema migration.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-22
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None

json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "ingestion_runs",
        sa.Column("run_id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("file_order", sa.String(length=32), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_records", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accepted_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("dead_letter_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="running"),
    )

    op.create_table(
        "raw_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("raw_event_type", sa.String(length=64), nullable=False),
        sa.Column("raw_payload", json_type, nullable=False),
        sa.Column("source_file", sa.String(length=255), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ingestion_run_id", sa.Integer(), sa.ForeignKey("ingestion_runs.run_id", ondelete="SET NULL"), nullable=True),
        sa.UniqueConstraint("event_id", name="uq_raw_events_event_id"),
    )
    op.create_index("ix_raw_events_source_file", "raw_events", ["source_file"])
    op.create_index("ix_raw_events_received_at", "raw_events", ["received_at"])

    op.create_table(
        "processed_events",
        sa.Column("event_id", sa.String(length=64), primary_key=True),
        sa.Column("raw_event_id", sa.Integer(), sa.ForeignKey("raw_events.id", ondelete="CASCADE"), nullable=False),
        sa.Column("schema_version", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("candidate_id", sa.String(length=32), nullable=False),
        sa.Column("account", sa.String(length=16), nullable=True),
        sa.Column("requirement_id", sa.String(length=32), nullable=True),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("occurred_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("stage", sa.String(length=64), nullable=False),
        sa.Column("slot_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("slot_timezone", sa.String(length=64), nullable=True),
        sa.Column("rescheduled", sa.Boolean(), nullable=True),
        sa.Column("deployment_id", sa.String(length=32), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("sprint_score", sa.Integer(), nullable=True),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("event_id", name="uq_processed_events_event_id"),
    )
    op.create_index("ix_processed_events_candidate_time", "processed_events", ["candidate_id", "occurred_at"])
    op.create_index("ix_processed_events_account_req", "processed_events", ["account", "requirement_id"])
    op.create_index("ix_processed_events_type", "processed_events", ["event_type"])

    op.create_table(
        "candidate_current_stage",
        sa.Column("candidate_id", sa.String(length=32), primary_key=True),
        sa.Column("current_stage", sa.String(length=64), nullable=False),
        sa.Column("last_event_id", sa.String(length=64), sa.ForeignKey("processed_events.event_id", ondelete="CASCADE"), nullable=False),
        sa.Column("last_event_type", sa.String(length=64), nullable=False),
        sa.Column("last_occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_occurred_at_ms", sa.BigInteger(), nullable=False),
        sa.Column("last_account", sa.String(length=16), nullable=True),
        sa.Column("last_requirement_id", sa.String(length=32), nullable=True),
        sa.Column("latest_sprint_score", sa.Integer(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_ccs_stage", "candidate_current_stage", ["current_stage"])
    op.create_index("ix_ccs_account", "candidate_current_stage", ["last_account"])

    op.create_table(
        "dead_letter_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("raw_payload", sa.Text(), nullable=False),
        sa.Column("error_code", sa.String(length=64), nullable=False),
        sa.Column("error_reason", sa.Text(), nullable=False),
        sa.Column("source_file", sa.String(length=255), nullable=True),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="quarantined"),
    )
    op.create_index("ix_dle_status", "dead_letter_events", ["status"])
    op.create_index("ix_dle_reason", "dead_letter_events", ["error_code"])
    op.create_index("ix_dle_received_at", "dead_letter_events", ["received_at"])

    op.create_table(
        "requirements",
        sa.Column("requirement_id", sa.String(length=32), primary_key=True),
        sa.Column("account", sa.String(length=16), nullable=False),
        sa.Column("role", sa.String(length=128), nullable=False),
        sa.Column("headcount", sa.Integer(), nullable=False),
        sa.Column("min_cgpa", sa.Float(), nullable=False),
        sa.Column("raised_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
    )
    op.create_index("ix_req_account_raised", "requirements", ["account", "raised_at"])

    op.create_table(
        "deployments",
        sa.Column("deployment_id", sa.String(length=32), primary_key=True),
        sa.Column("candidate_id", sa.String(length=32), nullable=False),
        sa.Column("account", sa.String(length=16), nullable=False),
        sa.Column("role", sa.String(length=128), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("sprint_score", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(length=16), nullable=False, server_default="csv"),
        sa.Column("offboard_reason", sa.String(length=128), nullable=True),
    )
    op.create_index("ix_dep_account_start", "deployments", ["account", "start_date"])
    op.create_index("ix_dep_candidate", "deployments", ["candidate_id"])

    op.create_table(
        "messages",
        sa.Column("message_id", sa.String(length=64), primary_key=True),
        sa.Column("channel", sa.String(length=32), nullable=False),
        sa.Column("recipient_type", sa.String(length=32), nullable=False),
        sa.Column("recipient_id", sa.String(length=64), nullable=False),
        sa.Column("account", sa.String(length=16), nullable=False),
        sa.Column("requirement_id", sa.String(length=32), nullable=True),
        sa.Column("template", sa.String(length=64), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recipient_timezone", sa.String(length=64), nullable=False),
        sa.Column("delivery_status", sa.String(length=32), nullable=False),
        sa.Column("error", sa.String(length=128), nullable=True),
    )
    op.create_index("ix_msg_account_sent", "messages", ["account", "sent_at"])
    op.create_index("ix_msg_template_status", "messages", ["template", "delivery_status"])

    op.create_table(
        "agent_traces",
        sa.Column("run_id", sa.String(length=64), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("account", sa.String(length=16), nullable=False),
        sa.Column("requirement_id", sa.String(length=32), nullable=False),
        sa.Column("model", sa.String(length=64), nullable=False),
        sa.Column("input_data", json_type, nullable=False),
        sa.Column("tool_calls", json_type, nullable=False),
        sa.Column("final_picks", json_type, nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=False),
        sa.Column("tokens", json_type, nullable=False),
    )
    op.create_index("ix_trace_account_req", "agent_traces", ["account", "requirement_id"])


def downgrade() -> None:
    op.drop_table("agent_traces")
    op.drop_table("messages")
    op.drop_table("deployments")
    op.drop_table("requirements")
    op.drop_table("dead_letter_events")
    op.drop_table("candidate_current_stage")
    op.drop_table("processed_events")
    op.drop_table("raw_events")
    op.drop_table("ingestion_runs")
