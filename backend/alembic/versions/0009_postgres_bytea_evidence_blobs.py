"""Add evidence_blobs table for persistent PostgreSQL BYTEA evidence storage.

Revision ID: 0009_postgres_bytea_blobs
Revises: 0008_finding_verifications
Create Date: 2026-12-20 09:45:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0009_postgres_bytea_blobs"
down_revision = "0008_finding_verifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "evidence_blobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("storage_key", sa.String(length=512), nullable=False),
        sa.Column("content_bytes", sa.LargeBinary(), nullable=False),
        sa.Column("file_size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("case_id", "storage_key", name="uq_evidence_blobs_case_key"),
    )
    op.create_index("ix_evidence_blobs_case_id", "evidence_blobs", ["case_id"])
    op.create_index("ix_evidence_blobs_sha256_hash", "evidence_blobs", ["sha256_hash"])


def downgrade() -> None:
    op.drop_index("ix_evidence_blobs_sha256_hash", table_name="evidence_blobs")
    op.drop_index("ix_evidence_blobs_case_id", table_name="evidence_blobs")
    op.drop_table("evidence_blobs")
