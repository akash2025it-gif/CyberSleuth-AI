"""Add evidence processing jobs, rejected rows, parsed record tables, and evidence file provenance columns.

Revision ID: 0003_evidence_processing_engine
Revises: 0002_case_conversations_and_indicators
Create Date: 2026-12-09 17:58:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

from app.db.base import JSONBCompat

revision = "0003_evidence_processing_engine"
down_revision = "0002_case_conversations_and_indicators"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Extend evidence_files with integrity & parsing summary columns
    op.add_column(
        "evidence_files",
        sa.Column("integrity_status", sa.String(length=32), nullable=False, server_default="verified"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("detected_header_row", sa.Integer(), nullable=True),
    )
    op.add_column(
        "evidence_files",
        sa.Column("total_rows_read", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("parsed_rows_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("rejected_rows_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("warning_count", sa.Integer(), nullable=False, server_default="0"),
    )
    op.add_column(
        "evidence_files",
        sa.Column("warnings_json", JSONBCompat, nullable=True),
    )
    op.add_column(
        "evidence_files",
        sa.Column("parser_metadata_json", JSONBCompat, nullable=True),
    )
    op.add_column(
        "evidence_files",
        sa.Column("ocr_recommended", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "evidence_files",
        sa.Column("ocr_status", sa.String(length=32), nullable=True),
    )
    op.add_column(
        "evidence_files",
        sa.Column("last_parsed_at", sa.DateTime(timezone=True), nullable=True),
    )

    # 2. Resumable evidence processing jobs
    op.create_table(
        "evidence_processing_jobs",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("initiated_by_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("job_type", sa.String(length=32), nullable=False, server_default="parse"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("selected_file_ids_json", JSONBCompat, nullable=False),
        sa.Column("completed_file_ids_json", JSONBCompat, nullable=False),
        sa.Column("last_checkpoint_file_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("total_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_files", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_rows_read", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_parsed_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_rejected_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_warnings", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_evidence_processing_jobs_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["initiated_by_id"],
            ["users.id"],
            ondelete="SET NULL",
            name="fk_evidence_processing_jobs_initiated_by_id_users",
        ),
    )
    op.create_index("ix_evidence_processing_jobs_case_id", "evidence_processing_jobs", ["case_id"])
    op.create_index("ix_evidence_processing_jobs_status", "evidence_processing_jobs", ["status"])

    # 3. Rejected rows tracking (zero silent drops)
    op.create_table(
        "evidence_rejected_rows",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("job_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("source_row_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_page_number", sa.Integer(), nullable=True),
        sa.Column("source_sheet_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("reason_detail", sa.Text(), nullable=False),
        sa.Column("raw_excerpt", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_evidence_rejected_rows_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_evidence_rejected_rows_evidence_file_id_evidence_files",
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["evidence_processing_jobs.id"],
            ondelete="SET NULL",
            name="fk_evidence_rejected_rows_job_id_evidence_processing_jobs",
        ),
    )
    op.create_index("ix_evidence_rejected_rows_case_id", "evidence_rejected_rows", ["case_id"])
    op.create_index(
        "ix_evidence_rejected_rows_evidence_file_id",
        "evidence_rejected_rows",
        ["evidence_file_id"],
    )
    op.create_index(
        "ix_evidence_rejected_case_file",
        "evidence_rejected_rows",
        ["case_id", "evidence_file_id"],
    )

    # 4. Normalized CDR records
    op.create_table(
        "cdr_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("source_sheet_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("source_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("calling_number", sa.String(length=64), nullable=True),
        sa.Column("called_number", sa.String(length=64), nullable=True),
        sa.Column("call_datetime", sa.DateTime(timezone=True), nullable=True),
        sa.Column("call_datetime_raw", sa.String(length=128), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.Column("call_type", sa.String(length=64), nullable=True),
        sa.Column("imei", sa.String(length=32), nullable=True),
        sa.Column("imsi", sa.String(length=32), nullable=True),
        sa.Column("cell_id", sa.String(length=128), nullable=True),
        sa.Column("tower_location", sa.Text(), nullable=True),
        sa.Column("raw_reference", sa.String(length=255), nullable=False),
        sa.Column("raw_row_json", JSONBCompat, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_cdr_records_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_cdr_records_evidence_file_id_evidence_files",
        ),
        sa.UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            name="uq_cdr_records_file_sheet_row",
        ),
    )
    op.create_index("ix_cdr_records_case_id", "cdr_records", ["case_id"])
    op.create_index("ix_cdr_records_evidence_file_id", "cdr_records", ["evidence_file_id"])
    op.create_index("ix_cdr_records_calling_number", "cdr_records", ["calling_number"])
    op.create_index("ix_cdr_records_called_number", "cdr_records", ["called_number"])
    op.create_index("ix_cdr_records_call_datetime", "cdr_records", ["call_datetime"])
    op.create_index("ix_cdr_records_imei", "cdr_records", ["imei"])
    op.create_index("ix_cdr_records_case_file", "cdr_records", ["case_id", "evidence_file_id"])

    # 5. Normalized IPDR records
    op.create_table(
        "ipdr_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False),
        sa.Column("source_sheet_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("source_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("source_ip", sa.String(length=64), nullable=True),
        sa.Column("destination_ip", sa.String(length=64), nullable=True),
        sa.Column("source_port", sa.Integer(), nullable=True),
        sa.Column("destination_port", sa.Integer(), nullable=True),
        sa.Column("public_ip", sa.String(length=64), nullable=True),
        sa.Column("nat_info", sa.String(length=255), nullable=True),
        sa.Column("protocol", sa.String(length=32), nullable=True),
        sa.Column("session_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("session_start_raw", sa.String(length=128), nullable=True),
        sa.Column("data_volume_bytes", sa.BigInteger(), nullable=True),
        sa.Column("subscriber_id", sa.String(length=128), nullable=True),
        sa.Column("raw_reference", sa.String(length=255), nullable=False),
        sa.Column("raw_row_json", JSONBCompat, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_ipdr_records_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_ipdr_records_evidence_file_id_evidence_files",
        ),
        sa.UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            name="uq_ipdr_records_file_sheet_row",
        ),
    )
    op.create_index("ix_ipdr_records_case_id", "ipdr_records", ["case_id"])
    op.create_index("ix_ipdr_records_evidence_file_id", "ipdr_records", ["evidence_file_id"])
    op.create_index("ix_ipdr_records_source_ip", "ipdr_records", ["source_ip"])
    op.create_index("ix_ipdr_records_destination_ip", "ipdr_records", ["destination_ip"])
    op.create_index("ix_ipdr_records_session_start", "ipdr_records", ["session_start"])
    op.create_index("ix_ipdr_records_case_file", "ipdr_records", ["case_id", "evidence_file_id"])

    # 6. Normalized CAF subscriber records
    op.create_table(
        "caf_records",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_page_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_sheet_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("source_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("msisdn", sa.String(length=64), nullable=True),
        sa.Column("subscriber_name", sa.String(length=255), nullable=True),
        sa.Column("father_or_spouse_name", sa.String(length=255), nullable=True),
        sa.Column("dob", sa.String(length=64), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("identity_type", sa.String(length=64), nullable=True),
        sa.Column("identity_number", sa.String(length=128), nullable=True),
        sa.Column("sim_iccid", sa.String(length=64), nullable=True),
        sa.Column("imei_at_activation", sa.String(length=32), nullable=True),
        sa.Column("activation_date", sa.String(length=64), nullable=True),
        sa.Column("operator_name", sa.String(length=128), nullable=True),
        sa.Column("circle_name", sa.String(length=128), nullable=True),
        sa.Column("raw_reference", sa.String(length=255), nullable=False),
        sa.Column("raw_row_json", JSONBCompat, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_caf_records_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_caf_records_evidence_file_id_evidence_files",
        ),
        sa.UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            "source_page_number",
            name="uq_caf_records_file_sheet_row_page",
        ),
    )
    op.create_index("ix_caf_records_case_id", "caf_records", ["case_id"])
    op.create_index("ix_caf_records_evidence_file_id", "caf_records", ["evidence_file_id"])
    op.create_index("ix_caf_records_msisdn", "caf_records", ["msisdn"])
    op.create_index("ix_caf_records_imei_at_activation", "caf_records", ["imei_at_activation"])
    op.create_index("ix_caf_records_case_file", "caf_records", ["case_id", "evidence_file_id"])

    # 7. Normalized bank transactions
    op.create_table(
        "bank_transactions",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_row_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_page_number", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("source_sheet_name", sa.String(length=128), nullable=False, server_default=""),
        sa.Column("source_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("account_number", sa.String(length=64), nullable=True),
        sa.Column("transaction_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("transaction_date_raw", sa.String(length=64), nullable=True),
        sa.Column("narration", sa.Text(), nullable=True),
        sa.Column("debit_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("credit_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("balance_amount", sa.Numeric(18, 2), nullable=True),
        sa.Column("payment_mode", sa.String(length=64), nullable=True),
        sa.Column("counterparty", sa.String(length=255), nullable=True),
        sa.Column("upi_reference", sa.String(length=128), nullable=True),
        sa.Column("raw_reference", sa.String(length=255), nullable=False),
        sa.Column("raw_row_json", JSONBCompat, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_bank_transactions_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_bank_transactions_evidence_file_id_evidence_files",
        ),
        sa.UniqueConstraint(
            "evidence_file_id",
            "source_sheet_name",
            "source_row_number",
            "source_page_number",
            name="uq_bank_transactions_file_sheet_row_page",
        ),
    )
    op.create_index("ix_bank_transactions_case_id", "bank_transactions", ["case_id"])
    op.create_index("ix_bank_transactions_evidence_file_id", "bank_transactions", ["evidence_file_id"])
    op.create_index("ix_bank_transactions_account_number", "bank_transactions", ["account_number"])
    op.create_index("ix_bank_transactions_transaction_date", "bank_transactions", ["transaction_date"])
    op.create_index("ix_bank_transactions_upi_reference", "bank_transactions", ["upi_reference"])
    op.create_index("ix_bank_transactions_case_file", "bank_transactions", ["case_id", "evidence_file_id"])

    # 8. Document / OCR page extracts
    op.create_table(
        "document_extracts",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("case_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("evidence_file_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_page_number", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("source_sha256_hash", sa.String(length=64), nullable=False),
        sa.Column("extraction_method", sa.String(length=32), nullable=False, server_default="pymupdf_text"),
        sa.Column("extracted_text", sa.Text(), nullable=False, server_default=""),
        sa.Column("ocr_confidence", sa.Float(), nullable=True),
        sa.Column("raw_reference", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["case_id"],
            ["cases.id"],
            ondelete="CASCADE",
            name="fk_document_extracts_case_id_cases",
        ),
        sa.ForeignKeyConstraint(
            ["evidence_file_id"],
            ["evidence_files.id"],
            ondelete="CASCADE",
            name="fk_document_extracts_evidence_file_id_evidence_files",
        ),
        sa.UniqueConstraint(
            "evidence_file_id",
            "source_page_number",
            "extraction_method",
            name="uq_document_extracts_file_page_method",
        ),
    )
    op.create_index("ix_document_extracts_case_id", "document_extracts", ["case_id"])
    op.create_index("ix_document_extracts_evidence_file_id", "document_extracts", ["evidence_file_id"])
    op.create_index("ix_document_extracts_case_file", "document_extracts", ["case_id", "evidence_file_id"])


def downgrade() -> None:
    op.drop_table("document_extracts")
    op.drop_table("bank_transactions")
    op.drop_table("caf_records")
    op.drop_table("ipdr_records")
    op.drop_table("cdr_records")
    op.drop_table("evidence_rejected_rows")
    op.drop_table("evidence_processing_jobs")

    for col in (
        "last_parsed_at",
        "ocr_status",
        "ocr_recommended",
        "parser_metadata_json",
        "warnings_json",
        "warning_count",
        "rejected_rows_count",
        "parsed_rows_count",
        "total_rows_read",
        "detected_header_row",
        "integrity_status",
    ):
        op.drop_column("evidence_files", col)
