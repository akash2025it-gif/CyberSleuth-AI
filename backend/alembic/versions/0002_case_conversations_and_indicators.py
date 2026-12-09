"""Add persistent case conversation messages and cross-case indicator index.

Revision ID: 0002_case_conversations_and_indicators
Revises: 0001_initial_foundation
Create Date: 2026-12-09 16:15:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import JSONBCompat

revision = "0002_case_conversations_and_indicators"
down_revision = "0001_initial_foundation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "case_conversation_messages",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=24), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("source_refs_json", JSONBCompat, nullable=True),
        sa.Column("model_metadata_json", JSONBCompat, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_case_conversation_messages_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name="fk_case_conversation_messages_user_id_users",
        ),
    )
    op.create_index(
        "ix_case_conversation_messages_case_id",
        "case_conversation_messages",
        ["case_id"],
    )
    op.create_index(
        "ix_case_conversation_messages_created_at",
        "case_conversation_messages",
        ["created_at"],
    )

    op.create_table(
        "case_indicators",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("indicator_type", sa.String(length=32), nullable=False),
        sa.Column("normalized_value", sa.String(length=256), nullable=False),
        sa.Column("raw_value", sa.String(length=256), nullable=False),
        sa.Column("source_type", sa.String(length=48), nullable=False),
        sa.Column("source_reference", sa.String(length=512), nullable=False),
        sa.Column("confidence_note", sa.String(length=256), nullable=True),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_case_indicators_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="RESTRICT",
            name="fk_case_indicators_created_by_id_users",
        ),
        sa.UniqueConstraint(
            "case_id",
            "indicator_type",
            "normalized_value",
            "source_reference",
            name="uq_case_indicators_case_type_val_src",
        ),
    )
    op.create_index("ix_case_indicators_case_id", "case_indicators", ["case_id"])
    op.create_index(
        "ix_case_indicators_indicator_type",
        "case_indicators",
        ["indicator_type"],
    )
    op.create_index(
        "ix_case_indicators_normalized_value",
        "case_indicators",
        ["normalized_value"],
    )


def downgrade() -> None:
    op.drop_table("case_indicators")
    op.drop_table("case_conversation_messages")
