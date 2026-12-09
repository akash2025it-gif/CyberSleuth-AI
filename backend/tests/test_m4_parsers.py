"""Milestone 4 Stage 4 parser tests across multiple realistic CDR, IPDR, CAF, Bank, and Document layouts."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import fitz
import openpyxl
import pytest

from app.parsers.bank_parser import parse_bank_file
from app.parsers.caf_parser import parse_caf_file
from app.parsers.cdr_parser import parse_cdr_file
from app.parsers.document_parser import OCRUnavailableError, extract_document_pages, run_explicit_ocr_on_file
from app.parsers.ipdr_parser import parse_ipdr_file


def _consume_batches(gen):
    parsed = []
    rejected = []
    warnings = []
    rows_read = 0
    meta = {}
    for batch in gen:
        parsed.extend(batch.parsed_records)
        rejected.extend(batch.rejected_rows)
        warnings.extend(batch.warnings)
        rows_read += batch.rows_read
        meta = batch.metadata
    return parsed, rejected, warnings, rows_read, meta


def test_cdr_parser_csv_with_banner_rows_and_xlsx(tmp_path: Path) -> None:
    # Layout 1: Telecom CSV with 3 banner metadata rows, separate date & time, HH:MM:SS duration, and bad rows
    csv_path = tmp_path / "jio_cdr.csv"
    csv_path.write_text(
        "\n".join(
            [
                "TELECOM OPERATOR: JIO INFOCOMM",
                "REQUEST REF: LEA-2026-991",
                "",
                "A_PARTY;B_PARTY;CALL_DATE;CALL_TIME;DURATION;CALL_TYPE;IMEI;FIRST_CGID;TOWER_ADDRESS",
                "+919876543210;09123456789;2026-12-01;22:15:10;00:02:15;CALL-OUT;356789012345678;404-45-101;Anna Nagar Tower",
                "9876543210;9988776655;01-12-2026;23:00:00;120;SMS-IN;356789012345678;404-45-102;T Nagar",
                ";;2026-12-01;10:00:00;10;CALL-IN;;;",
                "9876543210;9123456789;NOT_A_DATE;10:00:00;10;CALL-OUT;;;",
            ]
        ),
        encoding="utf-8",
    )

    parsed, rejected, _warnings, rows_read, meta = _consume_batches(
        parse_cdr_file(csv_path, relative_path="jio_cdr.csv")
    )
    assert rows_read == len(parsed) + len(rejected) == 4
    assert len(parsed) == 2
    assert len(rejected) == 2
    assert meta["header_row_number"] == 4
    assert parsed[0]["calling_number"] == "9876543210"
    assert parsed[0]["called_number"] == "9123456789"
    assert parsed[0]["duration_seconds"] == 135
    assert parsed[0]["source_row_number"] == 5
    assert parsed[0]["raw_reference"] == "jio_cdr.csv:row:5"
    assert rejected[0]["reason_code"] == "MISSING_PARTY_NUMBERS"
    assert rejected[1]["reason_code"] == "INVALID_CALL_TIMESTAMP"

    # Layout 2: XLSX workbook with metadata banner and sheet name provenance
    xlsx_path = tmp_path / "airtel_cdr.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "CDR_Dec"
    ws.append(["Airtel Law Enforcement Response"])
    ws.append(["Calling Number", "Called Number", "Call Date Time", "Dur(s)", "Cell ID"])
    ws.append([9876543210.0, 9000011111.0, "2026-12-02 09:30:00", 42, "404-10-88"])
    wb.save(xlsx_path)

    x_parsed, x_rej, _, x_read, _ = _consume_batches(
        parse_cdr_file(xlsx_path, relative_path="airtel_cdr.xlsx")
    )
    assert x_read == 1
    assert len(x_parsed) == 1
    assert len(x_rej) == 0
    assert x_parsed[0]["source_sheet_name"] == "CDR_Dec"
    assert x_parsed[0]["source_row_number"] == 3
    assert x_parsed[0]["raw_reference"] == "airtel_cdr.xlsx:CDR_Dec:row:3"


def test_ipdr_parser_validation_nat_and_rejections(tmp_path: Path) -> None:
    ipdr_path = tmp_path / "nat_ipdr.csv"
    ipdr_path.write_text(
        "\n".join(
            [
                "ISP IPDR LOG EXPORT",
                "Source IP,Source Port,Destination IP,Destination Port,Public IP,NAT Details,Protocol,Start Time,Uplink Bytes,Downlink Bytes",
                "10.12.4.8,54321,172.217.160.78,443,198.51.100.44,CGNAT-POOL-2,TCP,2026-12-01 18:10:00,1500,8500",
                "999.999.1.1,54321,172.217.160.78,443,198.51.100.44,CGNAT-POOL-2,TCP,2026-12-01 18:11:00,100,200",
                "10.12.4.8,70000,172.217.160.78,443,198.51.100.44,CGNAT-POOL-2,TCP,2026-12-01 18:12:00,100,200",
            ]
        ),
        encoding="utf-8",
    )

    parsed, rejected, _, rows_read, _ = _consume_batches(
        parse_ipdr_file(ipdr_path, relative_path="nat_ipdr.csv")
    )
    assert rows_read == len(parsed) + len(rejected) == 3
    assert len(parsed) == 1
    assert parsed[0]["source_ip"] == "10.12.4.8"
    assert parsed[0]["public_ip"] == "198.51.100.44"
    assert parsed[0]["data_volume_bytes"] == 10000
    assert parsed[0]["raw_reference"] == "nat_ipdr.csv:row:3"
    assert [r["reason_code"] for r in rejected] == ["INVALID_IP_ADDRESS", "INVALID_PORT"]


def test_caf_parser_tabular_and_pdf(tmp_path: Path) -> None:
    # XLSX CAF
    xlsx_path = tmp_path / "caf_bulk.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["MSISDN", "Subscriber Name", "Father Name", "SIM ICCID", "IMEI at Activation", "Operator"])
    ws.append(["9876543210", "Arun Kumar", "Sundar Raj", "899100090011223344", "356789012345678", "Airtel"])
    ws.append(["", "", "", "", "", "Airtel"])  # missing identifiers -> rejected
    wb.save(xlsx_path)

    parsed, rejected, _, rows_read, _ = _consume_batches(
        parse_caf_file(xlsx_path, relative_path="caf_bulk.xlsx")
    )
    assert rows_read == len(parsed) + len(rejected) == 2
    assert len(parsed) == 1
    assert parsed[0]["subscriber_name"] == "Arun Kumar"
    assert len(rejected) == 1

    # PDF CAF
    pdf_path = tmp_path / "single_caf.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 72),
        "CUSTOMER APPLICATION FORM\nMSISDN: +919876543210\nSubscriber Name: Meera Krishnan\nSIM ICCID: 8991998877665544\nOperator: Jio\nCircle: Tamil Nadu",
    )
    doc.save(str(pdf_path))
    doc.close()

    p_parsed, p_rej, _, p_read, _ = _consume_batches(
        parse_caf_file(pdf_path, relative_path="single_caf.pdf")
    )
    assert p_read == 1
    assert len(p_parsed) == 1
    assert len(p_rej) == 0
    assert p_parsed[0]["source_page_number"] == 1
    assert p_parsed[0]["subscriber_name"] == "Meera Krishnan"
    assert p_parsed[0]["raw_reference"] == "single_caf.pdf:page:1"


def test_bank_parser_csv_dr_cr_and_pdf_statement(tmp_path: Path) -> None:
    # Layout 1: Bank CSV with account banner, unified Amount + Dr/Cr, UPI narration parsing, and bad row
    csv_path = tmp_path / "sbi_statement.csv"
    csv_path.write_text(
        "\n".join(
            [
                "STATE BANK OF INDIA STATEMENT",
                "Account No: 309812345678",
                "Txn Date,Particulars,Amount,Dr/Cr,Balance",
                "01/12/2026,UPI/DR/433612345678/RAMESH STORE/SBI,15000.00,DR,85000.00",
                "02/12/2026,UPI/CR/433698765432/SALARY/HDFC,50000.00,CR,135000.00",
                "BAD_DATE,UPI/DR/111/TEST,NOT_NUM,DR,100.00",
            ]
        ),
        encoding="utf-8",
    )

    parsed, rejected, _, rows_read, _ = _consume_batches(
        parse_bank_file(csv_path, relative_path="sbi_statement.csv")
    )
    assert rows_read == len(parsed) + len(rejected) == 3
    assert len(parsed) == 2
    assert len(rejected) == 1
    assert parsed[0]["account_number"] == "309812345678"
    assert parsed[0]["debit_amount"] == Decimal("15000.00")
    assert parsed[0]["credit_amount"] is None
    assert parsed[0]["payment_mode"] == "UPI"
    assert parsed[0]["upi_reference"] == "433612345678"
    assert parsed[0]["counterparty"] == "RAMESH STORE"
    assert parsed[1]["credit_amount"] == Decimal("50000.00")
    assert parsed[1]["raw_reference"] == "sbi_statement.csv:row:5"

    # Layout 2: Text PDF bank statement
    pdf_path = tmp_path / "bank_pdf.pdf"
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text(
        (50, 72),
        "Account Number: 998877665544\n03/12/2026 UPI/DR/991122334455/TRANSFER 12500.00 87500.00",
    )
    doc.save(str(pdf_path))
    doc.close()

    b_parsed, b_rej, _, b_read, _ = _consume_batches(
        parse_bank_file(pdf_path, relative_path="bank_pdf.pdf")
    )
    assert b_read == 1
    assert len(b_parsed) == 1
    assert len(b_rej) == 0
    assert b_parsed[0]["source_page_number"] == 1
    assert b_parsed[0]["debit_amount"] == Decimal("12500.00")
    assert b_parsed[0]["balance_amount"] == Decimal("87500.00")
    assert b_parsed[0]["raw_reference"] == "bank_pdf.pdf:page:1:row:1"


def test_document_extract_and_explicit_ocr_behavior(tmp_path: Path, monkeypatch) -> None:
    pdf_path = tmp_path / "scanned.pdf"
    doc = fitz.open()
    doc.new_page()  # blank scanned-like page
    doc.save(str(pdf_path))
    doc.close()

    extracts, ocr_recommended, warnings = extract_document_pages(
        pdf_path, relative_path="scanned.pdf"
    )
    assert len(extracts) == 1
    assert ocr_recommended is True
    assert warnings

    monkeypatch.setattr("shutil.which", lambda _name: None)
    with pytest.raises(OCRUnavailableError):
        run_explicit_ocr_on_file(pdf_path, relative_path="scanned.pdf")
