"""Add investigation_finding_verifications table for officer finding verification.

Revision ID: 0008_finding_verifications
Revises: 0007_browser_uploads_jobs
Create Date: 2026-12-19 15:00:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_finding_verifications"
down_revision = "0007_browser_uploads_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")
    op.create_table(
        "investigation_finding_verifications",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "case_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("cases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("target_key", sa.String(length=256), nullable=False),
        sa.Column("target_kind", sa.String(length=32), nullable=False),
        sa.Column("target_label", sa.String(length=256), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="pending"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("supporting_evidence_refs", json_type, nullable=True),
        sa.Column(
            "verified_by_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("verified_by_name", sa.String(length=200), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("case_id", "target_key", name="uq_finding_verifications_case_target"),
    )
    op.create_index(
        "ix_investigation_finding_verifications_case_id",
        "investigation_finding_verifications",
        ["case_id"],
    )
    op.create_index(
        "ix_finding_verifications_case_status",
        "investigation_finding_verifications",
        ["case_id", "status"],
    )


def downgrade() -> None:
    op.drop_index("ix_finding_verifications_case_status", table_name="investigation_finding_verifications")
    op.drop_index("ix_investigation_finding_verifications_case_id", table_name="investigation_finding_verifications")
    op.drop_table("investigation_finding_verifications")
