"""Bank statement parser supporting CSV, XLSX, XLS, and text-based PDF layouts."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

import fitz

from app.parsers.common import (
    BANK_HINTS,
    clean_cell_text,
    detect_header_row,
    parse_decimal_amount,
    parse_flexible_datetime,
)
from app.parsers.tabular import TabularParseBatch, iter_tabular_batches, resolve_column_aliases

BANK_ALIASES: dict[str, tuple[str, ...]] = {
    "account_number": ("account_number", "account_no", "acct_no", "a_c_no"),
    "transaction_date": ("transaction_date", "txn_date", "tran_date", "date", "value_date", "posting_date"),
    "narration": ("narration", "particulars", "description", "remarks", "transaction_details", "details"),
    "debit_amount": ("debit_amount", "debit", "withdrawal", "withdrawal_amt", "dr_amt", "dr"),
    "credit_amount": ("credit_amount", "credit", "deposit", "deposit_amt", "cr_amt", "cr"),
    "amount": ("amount", "txn_amount", "transaction_amount"),
    "dr_cr": ("dr_cr", "type", "txn_type", "cr_dr"),
    "balance_amount": ("balance_amount", "balance", "closing_balance", "running_balance", "bal"),
    "payment_mode": ("payment_mode", "mode", "channel", "txn_mode", "instrument"),
    "counterparty": ("counterparty", "beneficiary", "remitter", "party", "merchant"),
    "upi_reference": ("upi_reference", "upi_ref", "utr", "utr_no", "rrn", "ref_no", "reference_no", "chq_ref_no"),
}

_ACCT_BANNER_RE = re.compile(r"(?i)account\s*(?:no|number|#)?\s*[:\-]\s*([A-Za-z0-9\-*]{6,24})")
_UPI_UTR_RE = re.compile(r"(?i)(?:UPI|IMPS|NEFT|RTGS)[/\-\s]+([A-Za-z0-9]{6,22})")
_MODE_RE = re.compile(r"\b(UPI|IMPS|NEFT|RTGS|ATM|POS|CARD|CASH|CHQ)\b", re.IGNORECASE)


def _infer_mode_and_upi(narration: str | None) -> tuple[str | None, str | None, str | None]:
    if not narration:
        return None, None, None
    mode_match = _MODE_RE.search(narration)
    mode = mode_match.group(1).upper() if mode_match else None
    upi_ref = None
    counterparty = None

    if "UPI" in narration.upper():
        parts = [p.strip() for p in narration.split("/") if p.strip()]
        if len(parts) >= 3:
            # Typical UPI/DR/123456789012/MERCHANT/BANK or UPI/123456789/Name
            for part in parts[1:]:
                if re.fullmatch(r"\d{9,18}", part):
                    upi_ref = part
                    break
            if len(parts) >= 4 and parts[1].upper() in {"DR", "CR"}:
                counterparty = parts[3]
            elif len(parts) >= 3 and not re.fullmatch(r"\d{6,}", parts[2]):
                counterparty = parts[2]
    if not upi_ref:
        m = _UPI_UTR_RE.search(narration)
        if m:
            upi_ref = m.group(1)
    return mode, counterparty, upi_ref


def _extract_banner_account(meta: dict[str, Any]) -> str | None:
    for item in meta.get("banner_rows", []):
        m = _ACCT_BANNER_RE.search(item.get("text", ""))
        if m:
            return m.group(1).strip()
    return None


def _map_bank_row(
    row_number: int,
    sheet_name: str,
    fields: dict[str, Any],
    raw_dict: dict[str, Any],
    meta: dict[str, Any],
    *,
    rel_path: str,
    page_number: int = 0,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    excerpt = json.dumps({k: clean_cell_text(v) for k, v in raw_dict.items()}, ensure_ascii=False)[:400]

    # Skip obvious repeated page-header rows inside PDFs/multi-page exports without discarding silently—wait:
    # Check date parsing cleanly
    txn_dt, txn_dt_raw = parse_flexible_datetime(fields.get("transaction_date"))
    narration = clean_cell_text(fields.get("narration")) or None

    debit_raw = fields.get("debit_amount")
    credit_raw = fields.get("credit_amount")
    debit = parse_decimal_amount(debit_raw)
    credit = parse_decimal_amount(credit_raw)

    # Support unified Amount + Dr/Cr column
    if debit is None and credit is None and fields.get("amount") is not None:
        amt = parse_decimal_amount(fields.get("amount"))
        drcr = clean_cell_text(fields.get("dr_cr")).upper()
        if amt is not None:
            if drcr.startswith("C"):
                credit = abs(amt)
            elif drcr.startswith("D"):
                debit = abs(amt)
            elif amt < 0:
                debit = abs(amt)
            else:
                credit = amt

    balance = parse_decimal_amount(fields.get("balance_amount"))

    # Reject rows lacking valid date OR unparseable numeric debit/credit values
    if not txn_dt and debit is None and credit is None:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_page_number": page_number or None,
                "source_sheet_name": sheet_name,
                "reason_code": "NON_TRANSACTION_OR_INVALID_ROW",
                "reason_detail": "Row lacks both a valid transaction date and a valid debit/credit amount.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    if txn_dt_raw and txn_dt is None:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_page_number": page_number or None,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_TRANSACTION_DATE",
                "reason_detail": f"Unparseable transaction date '{txn_dt_raw}'.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    if (clean_cell_text(debit_raw) not in {"", "-", "--", "NA", "N/A"} and debit is None) or (
        clean_cell_text(credit_raw) not in {"", "-", "--", "NA", "N/A"} and credit is None
    ):
        return (
            None,
            {
                "source_row_number": row_number,
                "source_page_number": page_number or None,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_CURRENCY_AMOUNT",
                "reason_detail": "Debit or credit column contains a non-numeric value.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    inferred_mode, inferred_party, inferred_upi = _infer_mode_and_upi(narration)
    account_no = clean_cell_text(fields.get("account_number")) or _extract_banner_account(meta)
    mode = clean_cell_text(fields.get("payment_mode")) or inferred_mode
    counterparty = clean_cell_text(fields.get("counterparty")) or inferred_party
    upi_ref = clean_cell_text(fields.get("upi_reference")) or inferred_upi

    loc_ref = (
        f"page:{page_number}:row:{row_number}"
        if page_number
        else f"{(sheet_name + ':') if sheet_name else ''}row:{row_number}"
    )

    parsed = {
        "source_row_number": row_number,
        "source_page_number": page_number,
        "source_sheet_name": sheet_name,
        "account_number": account_no,
        "transaction_date": txn_dt,
        "transaction_date_raw": txn_dt_raw,
        "narration": narration,
        "debit_amount": debit,
        "credit_amount": credit,
        "balance_amount": balance,
        "payment_mode": mode,
        "counterparty": counterparty,
        "upi_reference": upi_ref,
        "raw_reference": f"{rel_path}:{loc_ref}",
        "raw_row_json": {k: clean_cell_text(v) for k, v in raw_dict.items()},
    }
    return parsed, None, []


def _parse_bank_pdf(file_path: Path, *, relative_path: str) -> Iterator[TabularParseBatch]:
    doc = fitz.open(str(file_path))
    batch = TabularParseBatch(
        sheet_name="",
        header_row_number=0,
        metadata={"format": "pdf", "page_count": len(doc), "banner_rows": []},
    )
    try:
        for page_idx, page in enumerate(doc, start=1):
            page_text = (page.get_text("text") or "").strip()
            acct_match = _ACCT_BANNER_RE.search(page_text)
            if acct_match:
                batch.metadata["banner_rows"].append(
                    {"page": page_idx, "text": f"Account No: {acct_match.group(1)}"}
                )

            tables = []
            try:
                finder = page.find_tables()
                tables = finder.tables if finder else []
            except Exception:
                tables = []

            if tables:
                for tbl in tables:
                    extracted_rows = tbl.extract()
                    if not extracted_rows:
                        continue
                    numbered = [
                        (idx, [clean_cell_text(c) for c in row])
                        for idx, row in enumerate(extracted_rows, start=1)
                        if any(clean_cell_text(c) for c in row)
                    ]
                    if len(numbered) < 2:
                        continue
                    h_idx, headers, meta = detect_header_row(numbered, BANK_HINTS)
                    meta["banner_rows"] = meta.get("banner_rows", []) + batch.metadata["banner_rows"]
                    col_map = resolve_column_aliases(headers, BANK_ALIASES)
                    for rnum, cells in numbered[h_idx + 1 :]:
                        raw_dict = {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers)}
                        typed = {
                            canon: (cells[c_i] if c_i < len(cells) else "")
                            for canon, c_i in col_map.items()
                        }
                        batch.rows_read += 1
                        parsed, rej, warns = _map_bank_row(
                            rnum,
                            "",
                            typed,
                            raw_dict,
                            meta,
                            rel_path=relative_path,
                            page_number=page_idx,
                        )
                        batch.warnings.extend(warns)
                        if parsed:
                            batch.parsed_records.append(parsed)
                        elif rej:
                            batch.rejected_rows.append(rej)
            else:
                # Line-based PDF bank statement fallback (date at start of line + amounts)
                line_num = 0
                for raw_line in page_text.splitlines():
                    line = raw_line.strip()
                    if not line:
                        continue
                    date_match = re.match(
                        r"^(\d{2}[-/]\d{2}[-/]\d{4}|\d{4}[-/]\d{2}[-/]\d{2}|\d{2}-[A-Za-z]{3}-\d{4})\s+(.+)$",
                        line,
                    )
                    if not date_match:
                        continue
                    line_num += 1
                    date_str, rest = date_match.group(1), date_match.group(2)
                    nums = re.findall(r"(?<![A-Za-z0-9])([0-9,]+\.\d{2})(?![A-Za-z0-9])", rest)
                    debit_val = None
                    credit_val = None
                    bal_val = None
                    if len(nums) >= 2:
                        bal_val = nums[-1]
                        amt_tok = nums[-2]
                        if re.search(r"\b(CR|CREDIT|DEPOSIT|BY)\b", rest, re.IGNORECASE):
                            credit_val = amt_tok
                        else:
                            debit_val = amt_tok
                    elif len(nums) == 1:
                        debit_val = nums[0]

                    raw_dict = {"date": date_str, "line": rest}
                    typed = {
                        "transaction_date": date_str,
                        "narration": rest,
                        "debit_amount": debit_val,
                        "credit_amount": credit_val,
                        "balance_amount": bal_val,
                    }
                    batch.rows_read += 1
                    parsed, rej, warns = _map_bank_row(
                        line_num,
                        "",
                        typed,
                        raw_dict,
                        batch.metadata,
                        rel_path=relative_path,
                        page_number=page_idx,
                    )
                    batch.warnings.extend(warns)
                    if parsed:
                        batch.parsed_records.append(parsed)
                    elif rej:
                        batch.rejected_rows.append(rej)

        yield batch
    finally:
        doc.close()


def parse_bank_file(
    file_path: Path, *, relative_path: str, chunk_size: int = 5000
) -> Iterator[TabularParseBatch]:
    """Stream bank statement transactions from CSV, XLSX, XLS, or text PDF."""
    if file_path.suffix.lower() == ".pdf":
        yield from _parse_bank_pdf(file_path, relative_path=relative_path)
        return

    yield from iter_tabular_batches(
        file_path,
        hint_keywords=BANK_HINTS,
        alias_groups=BANK_ALIASES,
        row_mapper=lambda rnum, sname, typed, raw, meta: _map_bank_row(
            rnum, sname, typed, raw, meta, rel_path=relative_path
        ),
        chunk_size=chunk_size,
    )
