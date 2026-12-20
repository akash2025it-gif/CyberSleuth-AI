"""Add browser upload metadata on evidence_files and async progress fields on evidence_processing_jobs.

Revision ID: 0007_browser_uploads_jobs
Revises: 0006_generated_documents
Create Date: 2026-12-15 11:40:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0007_browser_uploads_jobs"
down_revision = "0006_generated_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "evidence_files",
        sa.Column("intake_source", sa.String(length=32), nullable=False, server_default="local_folder"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("storage_backend", sa.String(length=32), nullable=False, server_default="local_folder"),
    )
    op.add_column("evidence_files", sa.Column("storage_key", sa.String(length=512), nullable=True))
    op.add_column("evidence_files", sa.Column("uploaded_by_id", sa.Uuid(as_uuid=True), nullable=True))
    op.add_column("evidence_files", sa.Column("uploaded_at", sa.DateTime(timezone=True), nullable=True))
    op.create_foreign_key(
        "fk_evidence_files_uploaded_by_id_users",
        "evidence_files",
        "users",
        ["uploaded_by_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_evidence_files_intake_source", "evidence_files", ["intake_source"])

    op.add_column(
        "evidence_processing_jobs",
        sa.Column("progress_percent", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "evidence_processing_jobs",
        sa.Column("current_file_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "evidence_processing_jobs",
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index(
        "ix_evidence_processing_jobs_case_status",
        "evidence_processing_jobs",
        ["case_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_evidence_processing_jobs_case_status", table_name="evidence_processing_jobs")
    op.drop_column("evidence_processing_jobs", "retry_count")
    op.drop_column("evidence_processing_jobs", "current_file_name")
    op.drop_column("evidence_processing_jobs", "progress_percent")

    op.drop_index("ix_evidence_files_intake_source", table_name="evidence_files")
    op.drop_constraint("fk_evidence_files_uploaded_by_id_users", "evidence_files", type_="foreignkey")
    op.drop_column("evidence_files", "uploaded_at")
    op.drop_column("evidence_files", "uploaded_by_id")
    op.drop_column("evidence_files", "storage_key")
    op.drop_column("evidence_files", "storage_backend")
    op.drop_column("evidence_files", "intake_source")
