"""Add case_conversation_summaries table for rolling token-budget conversation compaction.

Revision ID: 0004_conversation_context_compaction
Revises: 0003_evidence_processing_engine
Create Date: 2026-12-10 18:05:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import JSONBCompat

revision = "0004_conversation_context_compaction"
down_revision = "0003_evidence_processing_engine"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "case_conversation_summaries",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("summary_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("compacted_message_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("retained_recent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("covered_through_message_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("covered_message_ids_json", JSONBCompat, nullable=True),
        sa.Column("token_budget", sa.Integer(), nullable=False, server_default="1600"),
        sa.Column("compacted_token_estimate", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "generation_mode",
            sa.String(length=48),
            nullable=False,
            server_default="deterministic_local_compaction",
        ),
        sa.Column("summary_text", sa.Text(), nullable=False),
        sa.Column("structured_memory_json", JSONBCompat, nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_case_conv_summaries_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["covered_through_message_id"],
            ["case_conversation_messages.id"],
            ondelete="SET NULL",
            name="fk_case_conv_summaries_covered_msg_id",
        ),
        sa.UniqueConstraint(
            "case_id",
            "summary_version",
            name="uq_case_conversation_summaries_case_version",
        ),
    )
    op.create_index(
        "ix_case_conversation_summaries_case_id",
        "case_conversation_summaries",
        ["case_id"],
    )
    op.create_index(
        "ix_case_conversation_summaries_created_at",
        "case_conversation_summaries",
        ["created_at"],
    )
    op.create_index(
        "ix_case_conv_summaries_case_active",
        "case_conversation_summaries",
        ["case_id", "is_active"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_case_conv_summaries_case_active",
        table_name="case_conversation_summaries",
    )
    op.drop_index(
        "ix_case_conversation_summaries_created_at",
        table_name="case_conversation_summaries",
    )
    op.drop_index(
        "ix_case_conversation_summaries_case_id",
        table_name="case_conversation_summaries",
    )
    op.drop_table("case_conversation_summaries")
