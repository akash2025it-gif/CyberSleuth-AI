"""Add generated_documents table for immutable versioned FR-12 outputs.

Revision ID: 0006_generated_documents
Revises: 0005_ocr_confidence_review
Create Date: 2026-12-14 23:05:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import JSONBCompat

revision = "0006_generated_documents"
down_revision = "0005_ocr_confidence_review"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "generated_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("created_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("document_type", sa.String(length=48), nullable=False),
        sa.Column("output_format", sa.String(length=16), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("language", sa.String(length=16), nullable=False, server_default="en"),
        sa.Column("relative_output_path", sa.Text(), nullable=False),
        sa.Column("output_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("source_evidence_hashes_json", JSONBCompat, nullable=False),
        sa.Column("citations_json", JSONBCompat, nullable=False),
        sa.Column("missing_fields_json", JSONBCompat, nullable=False),
        sa.Column("confirmed_by_officer", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_generated_documents_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_id"],
            ["users.id"],
            ondelete="SET NULL",
            name="fk_generated_documents_created_by_id_users",
        ),
        sa.UniqueConstraint(
            "case_id",
            "document_type",
            "output_format",
            "version_number",
            name="uq_generated_docs_case_type_fmt_ver",
        ),
    )
    op.create_index("ix_generated_documents_case_id", "generated_documents", ["case_id"])
    op.create_index("ix_generated_documents_document_type", "generated_documents", ["document_type"])
    op.create_index(
        "ix_generated_docs_case_created",
        "generated_documents",
        ["case_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_generated_docs_case_created", table_name="generated_documents")
    op.drop_index("ix_generated_documents_document_type", table_name="generated_documents")
    op.drop_index("ix_generated_documents_case_id", table_name="generated_documents")
    op.drop_table("generated_documents")
