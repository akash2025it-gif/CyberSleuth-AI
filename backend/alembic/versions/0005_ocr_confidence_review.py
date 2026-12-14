"""Add OCR confidence flag and investigator review columns to document_extracts.

Revision ID: 0005_ocr_confidence_review
Revises: 0004_conversation_context_compaction
Create Date: 2026-12-11 18:45:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0005_ocr_confidence_review"
down_revision = "0004_conversation_context_compaction"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "document_extracts",
        sa.Column("is_low_confidence", sa.Boolean(), nullable=False, server_default=sa.false()),
    )
    op.add_column(
        "document_extracts",
        sa.Column(
            "review_status",
            sa.String(length=32),
            nullable=False,
            server_default="not_applicable",
        ),
    )
    op.add_column(
        "document_extracts",
        sa.Column("reviewed_text", sa.Text(), nullable=True),
    )
    op.add_column(
        "document_extracts",
        sa.Column("review_notes", sa.Text(), nullable=True),
    )
    op.add_column(
        "document_extracts",
        sa.Column("reviewed_by_id", sa.Uuid(as_uuid=True), nullable=True),
    )
    op.add_column(
        "document_extracts",
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "document_extracts",
        sa.Column("page_error", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_document_extracts_reviewed_by_id_users",
        "document_extracts",
        "users",
        ["reviewed_by_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_document_extracts_case_review",
        "document_extracts",
        ["case_id", "review_status"],
    )


def downgrade() -> None:
    op.drop_index("ix_document_extracts_case_review", table_name="document_extracts")
    op.drop_constraint(
        "fk_document_extracts_reviewed_by_id_users",
        "document_extracts",
        type_="foreignkey",
    )
    op.drop_column("document_extracts", "page_error")
    op.drop_column("document_extracts", "reviewed_at")
    op.drop_column("document_extracts", "reviewed_by_id")
    op.drop_column("document_extracts", "review_notes")
    op.drop_column("document_extracts", "reviewed_text")
    op.drop_column("document_extracts", "review_status")
    op.drop_column("document_extracts", "is_low_confidence")
