"""Shared parser utilities: safe read-only file inspection, header matching, and field normalization."""

from __future__ import annotations

import csv
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import fitz
import openpyxl
import xlrd

from app.models.evidence import EvidenceCategory

TABULAR_EXTENSIONS = {".csv", ".tsv", ".txt", ".xlsx", ".xls"}
PDF_EXTENSIONS = {".pdf"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SUPPORTED_EXTENSIONS = TABULAR_EXTENSIONS | PDF_EXTENSIONS | IMAGE_EXTENSIONS

HEADER_STOP_PREFIXES = ("=~", "+~", "-~", "@~")

DATETIME_FORMATS = (
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%SZ",
    "%d-%m-%Y %H:%M:%S",
    "%d-%m-%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%d-%b-%Y %H:%M:%S",
    "%d-%b-%Y",
    "%Y/%m/%d %H:%M:%S",
    "%Y-%m-%d",
    "%d-%m-%Y",
    "%d/%m/%Y",
)

CDR_HINTS = {
    "calling",
    "called",
    "calling_number",
    "called_number",
    "a_party",
    "b_party",
    "aparty",
    "bparty",
    "caller",
    "callee",
    "imei",
    "imsi",
    "cell_id",
    "cellid",
    "tower",
    "duration",
    "call_type",
    "call_date",
    "call_time",
    "first_cgid",
}

IPDR_HINTS = {
    "source_ip",
    "src_ip",
    "destination_ip",
    "dst_ip",
    "dest_ip",
    "source_port",
    "src_port",
    "destination_port",
    "dst_port",
    "dest_port",
    "public_ip",
    "nat_ip",
    "nat_info",
    "session_start",
    "session_end",
    "data_volume",
    "uplink",
    "downlink",
    "ipdr",
}

CAF_HINTS = {
    "subscriber_name",
    "customer_name",
    "father_name",
    "spouse_name",
    "father_spouse",
    "activation_date",
    "sim_iccid",
    "iccid",
    "identity_type",
    "identity_number",
    "id_proof",
    "aadhaar",
    "msisdn",
    "circle",
    "operator",
    "caf",
}

BANK_HINTS = {
    "narration",
    "particulars",
    "description",
    "remarks",
    "debit",
    "credit",
    "withdrawal",
    "deposit",
    "balance",
    "closing_balance",
    "dr_cr",
    "upi_ref",
    "upi_reference",
    "utr",
    "ifsc",
    "txn_date",
    "value_date",
    "transaction_date",
    "account_number",
    "account_no",
}


def ensure_path_inside_folder(candidate: Path, folder_root: Path) -> Path:
    """Resolve path and enforce strict containment inside the case evidence folder."""
    if candidate.is_symlink():
        raise ValueError(f"Symlink file rejected: {candidate.name}")
    resolved_root = folder_root.resolve(strict=True)
    resolved_file = candidate.resolve(strict=True)
    if not resolved_file.is_relative_to(resolved_root):
        raise ValueError(f"Path traversal rejected outside assigned folder: {candidate}")
    return resolved_file


def normalize_header(value: Any) -> str:
    """Normalize arbitrary column headers to lowercase underscore tokens."""
    if value is None:
        return ""
    text = str(value).strip().lower()
    text = re.sub(r"[^a-z0-9]+", "_", text)
    return text.strip("_")


def clean_cell_text(value: Any) -> str:
    """Convert cell values cleanly to stripped string without Excel float '.0' artifacts."""
    if value is None:
        return ""
    if isinstance(value, float):
        if value.is_integer():
            return str(int(value))
        return str(value)
    text = str(value).strip()
    if text.lower() in {"nan", "none", "null"}:
        return ""
    return text


def neutralize_formula_prefix(text: str) -> str:
    """Escape formula triggers if rendering/exporting untrusted cell strings."""
    if text and text[0] in ("=", "+", "-", "@") and not re.match(r"^-[0-9]+(\.[0-9]+)?$", text):
        return f"'{text}"
    return text


def normalize_phone_token(raw: str | None) -> str | None:
    """Normalize phone/MSISDN digits while keeping international/landline digits intact."""
    if not raw:
        return None
    cleaned = clean_cell_text(raw)
    if not cleaned:
        return None
    digits = re.sub(r"\D", "", cleaned)
    if len(digits) == 12 and digits.startswith("91"):
        return digits[2:]
    if len(digits) == 11 and digits.startswith("0"):
        return digits[1:]
    return digits or cleaned


def normalize_imei_token(raw: str | None) -> str | None:
    """Extract clean IMEI digits."""
    if not raw:
        return None
    digits = re.sub(r"\D", "", clean_cell_text(raw))
    return digits or None


def parse_flexible_datetime(raw: Any) -> tuple[datetime | None, str | None]:
    """Parse common Indian telecom/banking timestamps to UTC-aware datetime cleanly."""
    if raw is None:
        return None, None
    if isinstance(raw, datetime):
        dt = raw if raw.tzinfo is not None else raw.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc), raw.isoformat()

    raw_text = clean_cell_text(raw)
    if not raw_text:
        return None, None

    # ISO attempt first
    try:
        iso_dt = datetime.fromisoformat(raw_text.replace("Z", "+00:00"))
        if iso_dt.tzinfo is None:
            iso_dt = iso_dt.replace(tzinfo=timezone.utc)
        return iso_dt.astimezone(timezone.utc), raw_text
    except ValueError:
        pass

    for fmt in DATETIME_FORMATS:
        try:
            parsed = datetime.strptime(raw_text, fmt).replace(tzinfo=timezone.utc)
            return parsed, raw_text
        except ValueError:
            continue

    return None, raw_text


def parse_decimal_amount(raw: Any) -> Decimal | None:
    """Parse currency amounts cleanly (handles commas, INR/Rs prefixes, blanks, hyphens)."""
    if raw is None:
        return None
    if isinstance(raw, Decimal):
        return raw
    if isinstance(raw, (int, float)):
        try:
            return Decimal(str(raw)).quantize(Decimal("0.01"))
        except InvalidOperation:
            return None

    text = clean_cell_text(raw)
    if not text or text in {"-", "--", "NA", "N/A", "nil", "NIL"}:
        return None
    cleaned = re.sub(r"(?i)(inr|rs\.?|cr|dr|₹|\s|,)", "", text)
    if not cleaned:
        return None
    try:
        return Decimal(cleaned).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None


def parse_int_value(raw: Any) -> int | None:
    """Parse integer values safely."""
    if raw is None:
        return None
    if isinstance(raw, bool):
        return None
    if isinstance(raw, (int, float)):
        return int(raw)
    text = clean_cell_text(raw).replace(",", "")
    if not text:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def detect_header_row(
    rows: list[tuple[int, list[str]]],
    hint_keywords: set[str],
    max_scan_rows: int = 40,
) -> tuple[int, list[str], dict[str, Any]]:
    """
    Scan initial rows to locate the true column header row, separating metadata banners above it.

    Returns (header_list_index, normalized_headers, metadata_dict).
    """
    best_idx = 0
    best_score = -1
    limit = min(len(rows), max_scan_rows)

    for idx in range(limit):
        _row_num, cells = rows[idx]
        non_empty = [clean_cell_text(c) for c in cells if clean_cell_text(c)]
        if len(non_empty) < 2:
            continue
        norm_tokens = [normalize_header(c) for c in cells]
        token_set = {t for t in norm_tokens if t}

        exact_hits = len(token_set & hint_keywords)
        partial_hits = sum(
            1
            for tok in token_set
            if any(hint in tok or tok in hint for hint in hint_keywords if len(hint) >= 3)
        )
        score = exact_hits * 4 + partial_hits * 2 + min(len(non_empty), 10)
        if exact_hits == 0 and partial_hits == 0:
            # Penalize metadata rows like "Report Generated On: ..."
            score = 0
        if score > best_score:
            best_score = score
            best_idx = idx

    # Fallback if no hints hit cleanly: pick first row with >= 3 text-like non-empty columns
    if best_score <= 0:
        for idx in range(limit):
            _row_num, cells = rows[idx]
            non_empty = [clean_cell_text(c) for c in cells if clean_cell_text(c)]
            if len(non_empty) >= 3:
                best_idx = idx
                break

    header_row_num, header_cells = rows[best_idx]
    headers: list[str] = []
    seen: dict[str, int] = {}
    for col_i, cell in enumerate(header_cells):
        base = normalize_header(cell) or f"col_{col_i + 1}"
        count = seen.get(base, 0)
        seen[base] = count + 1
        headers.append(base if count == 0 else f"{base}_{count + 1}")

    banner_lines: list[dict[str, Any]] = []
    for meta_row_num, meta_cells in rows[:best_idx]:
        joined = " | ".join(c for c in (clean_cell_text(x) for x in meta_cells) if c)
        if joined:
            banner_lines.append({"row_number": meta_row_num, "text": joined[:500]})

    return best_idx, headers, {
        "header_row_number": header_row_num,
        "banner_rows": banner_lines,
        "columns": headers,
    }


def read_tabular_preview(file_path: Path, max_rows: int = 30) -> list[list[str]]:
    """Read a lightweight read-only preview of CSV/TSV/TXT/XLSX/XLS rows."""
    ext = file_path.suffix.lower()
    preview: list[list[str]] = []

    if ext in {".csv", ".tsv", ".txt"}:
        raw_bytes = file_path.read_bytes()[:262_144]  # 256 KB preview window only
        text = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                text = raw_bytes.decode(enc)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            text = raw_bytes.decode("latin-1", errors="replace")

        delimiter = "\t" if ext == ".tsv" else ","
        sample = "\n".join(text.splitlines()[:10])
        if ext in {".csv", ".txt"} and sample:
            try:
                sniffed = csv.Sniffer().sniff(sample, delimiters=",;\t|")
                delimiter = sniffed.delimiter
            except csv.Error:
                if ";" in sample and "," not in sample:
                    delimiter = ";"
                elif "|" in sample and "," not in sample:
                    delimiter = "|"

        reader = csv.reader(text.splitlines(), delimiter=delimiter)
        for idx, row in enumerate(reader):
            if idx >= max_rows:
                break
            preview.append([clean_cell_text(c) for c in row])
        return preview

    if ext == ".xlsx":
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        try:
            ws = wb.active
            if ws is not None:
                for idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if idx >= max_rows:
                        break
                    preview.append([clean_cell_text(c) for c in row])
        finally:
            wb.close()
        return preview

    if ext == ".xls":
        wb = xlrd.open_workbook(str(file_path), on_demand=True)
        try:
            if wb.nsheets > 0:
                sheet = wb.sheet_by_index(0)
                for row_i in range(min(sheet.nrows, max_rows)):
                    preview.append([clean_cell_text(sheet.cell_value(row_i, col_i)) for col_i in range(sheet.ncols)])
        finally:
            wb.release_resources()
        return preview

    return preview


def inspect_pdf_overview(file_path: Path, sample_pages: int = 3) -> tuple[str, bool, int]:
    """Inspect a PDF read-only via PyMuPDF to return sample text, ocr_recommended flag, and page count."""
    doc = fitz.open(str(file_path))
    try:
        page_count = len(doc)
        texts: list[str] = []
        for idx in range(min(page_count, sample_pages)):
            texts.append(doc[idx].get_text("text") or "")
        combined = "\n".join(texts).strip()
        non_space_chars = len(re.sub(r"\s+", "", combined))
        ocr_recommended = page_count > 0 and non_space_chars < 35
        return combined, ocr_recommended, page_count
    finally:
        doc.close()


def classify_evidence_file(
    file_path: Path,
) -> tuple[str, bool, dict[str, Any]]:
    """
    Detect likely evidence category and metadata without modifying or fully parsing the file.

    Returns (detected_category, ocr_recommended, scan_metadata).
    """
    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return (
            EvidenceCategory.UNSUPPORTED.value,
            False,
            {"reason": f"Unsupported file extension '{ext or '(none)'}'."},
        )

    if ext in IMAGE_EXTENSIONS:
        return (
            EvidenceCategory.IMAGE.value,
            True,
            {"kind": "image", "ocr_note": "Optional investigator-triggered OCR available."},
        )

    fname_lower = file_path.name.lower()

    if ext in PDF_EXTENSIONS:
        sample_text, ocr_recommended, page_count = inspect_pdf_overview(file_path)
        lowered_blob = f"{fname_lower}\n{sample_text.lower()}"
        if any(tok in lowered_blob for tok in ("statement of account", "opening balance", "closing balance", "ifsc", "narration", "upi/", "debit", "credit", "bank")):
            cat = EvidenceCategory.BANK.value
        elif any(tok in lowered_blob for tok in ("customer application", "subscriber name", "sim iccid", "activation date", "caf")):
            cat = EvidenceCategory.CAF.value
        elif any(tok in lowered_blob for tok in ("call detail", "calling number", "called number", "imei", "cdr")):
            cat = EvidenceCategory.CDR.value
        else:
            cat = EvidenceCategory.DOCUMENT.value
        return (
            cat,
            ocr_recommended,
            {
                "kind": "pdf",
                "page_count": page_count,
                "ocr_recommended": ocr_recommended,
            },
        )

    # Tabular / Text preview classification
    preview_rows = read_tabular_preview(file_path)
    norm_tokens: set[str] = set()
    for row in preview_rows:
        for cell in row:
            tok = normalize_header(cell)
            if tok:
                norm_tokens.add(tok)

    raw_text_blob = f"{fname_lower} " + " ".join(norm_tokens)

    def _score(hints: set[str], name_hints: tuple[str, ...]) -> int:
        token_hits = sum(
            2 if tok in hints else 1
            for tok in norm_tokens
            if tok in hints or any(h in tok for h in hints if len(h) >= 4)
        )
        name_bonus = 3 if any(nh in fname_lower for nh in name_hints) else 0
        return token_hits + name_bonus

    scores = {
        EvidenceCategory.CDR.value: _score(CDR_HINTS, ("cdr", "call_detail", "calldetail")),
        EvidenceCategory.IPDR.value: _score(IPDR_HINTS, ("ipdr", "ip_log", "nat_log")),
        EvidenceCategory.CAF.value: _score(CAF_HINTS, ("caf", "subscriber", "kyc")),
        EvidenceCategory.BANK.value: _score(BANK_HINTS, ("bank", "statement", "passbook", "ledger")),
    }
    best_cat, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score >= 3:
        detected = best_cat
    elif ext == ".txt":
        detected = (
            best_cat
            if best_score >= 2
            else EvidenceCategory.DOCUMENT.value
        )
    elif "cdr" in raw_text_blob:
        detected = EvidenceCategory.CDR.value
    else:
        detected = EvidenceCategory.OTHER.value

    return (
        detected,
        False,
        {"kind": "tabular", "preview_row_count": len(preview_rows), "classification_scores": scores},
    )
