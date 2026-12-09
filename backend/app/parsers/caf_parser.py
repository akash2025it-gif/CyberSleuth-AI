"""Customer Application Form (CAF) parser supporting tabular exports and text-based PDF CAFs."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

import fitz

from app.parsers.common import (
    CAF_HINTS,
    clean_cell_text,
    normalize_imei_token,
    normalize_phone_token,
)
from app.parsers.tabular import TabularParseBatch, iter_tabular_batches

CAF_ALIASES: dict[str, tuple[str, ...]] = {
    "msisdn": ("msisdn", "mobile_no", "mobile_number", "phone", "phone_number", "connection_no"),
    "subscriber_name": ("subscriber_name", "customer_name", "name", "applicant_name"),
    "father_or_spouse_name": ("father_or_spouse_name", "father_name", "spouse_name", "father_spouse", "guardian_name"),
    "dob": ("dob", "date_of_birth", "birth_date"),
    "address": ("address", "permanent_address", "local_address", "residential_address"),
    "identity_type": ("identity_type", "id_type", "id_proof_type", "poi_type"),
    "identity_number": ("identity_number", "id_number", "id_no", "poi_number", "aadhaar"),
    "sim_iccid": ("sim_iccid", "iccid", "sim_number", "sim_no"),
    "imei_at_activation": ("imei_at_activation", "imei", "activation_imei", "handset_imei"),
    "activation_date": ("activation_date", "date_of_activation", "act_date"),
    "operator_name": ("operator_name", "operator", "tsp", "service_provider"),
    "circle_name": ("circle_name", "circle", "lsa"),
}

PDF_CAF_PATTERNS: dict[str, re.Pattern[str]] = {
    "msisdn": re.compile(r"(?i)(?:msisdn|mobile\s*(?:no|number)?)\s*[:\-]\s*([^\n\r]+)"),
    "subscriber_name": re.compile(r"(?i)(?:subscriber\s*name|customer\s*name|applicant\s*name)\s*[:\-]\s*([^\n\r]+)"),
    "father_or_spouse_name": re.compile(r"(?i)(?:father(?:'s)?\s*/?\s*spouse(?:'s)?\s*name|father\s*name)\s*[:\-]\s*([^\n\r]+)"),
    "dob": re.compile(r"(?i)(?:dob|date\s*of\s*birth)\s*[:\-]\s*([^\n\r]+)"),
    "address": re.compile(r"(?i)(?:address|permanent\s*address)\s*[:\-]\s*([^\n\r]+)"),
    "identity_type": re.compile(r"(?i)(?:identity\s*type|id\s*(?:proof\s*)?type)\s*[:\-]\s*([^\n\r]+)"),
    "identity_number": re.compile(r"(?i)(?:identity\s*(?:no|number)|id\s*(?:no|number))\s*[:\-]\s*([^\n\r]+)"),
    "sim_iccid": re.compile(r"(?i)(?:sim\s*/?\s*iccid|iccid|sim\s*no)\s*[:\-]\s*([^\n\r]+)"),
    "imei_at_activation": re.compile(r"(?i)(?:imei(?:\s*at\s*activation)?)\s*[:\-]\s*([^\n\r]+)"),
    "activation_date": re.compile(r"(?i)(?:activation\s*date|date\s*of\s*activation)\s*[:\-]\s*([^\n\r]+)"),
    "operator_name": re.compile(r"(?i)(?:operator|tsp|service\s*provider)\s*[:\-]\s*([^\n\r]+)"),
    "circle_name": re.compile(r"(?i)(?:circle|lsa)\s*[:\-]\s*([^\n\r]+)"),
}


def _map_caf_row(
    row_number: int,
    sheet_name: str,
    fields: dict[str, Any],
    raw_dict: dict[str, Any],
    _meta: dict[str, Any],
    *,
    rel_path: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    excerpt = json.dumps({k: clean_cell_text(v) for k, v in raw_dict.items()}, ensure_ascii=False)[:400]
    msisdn = normalize_phone_token(clean_cell_text(fields.get("msisdn")))
    sub_name = clean_cell_text(fields.get("subscriber_name")) or None
    iccid = clean_cell_text(fields.get("sim_iccid")) or None

    if not msisdn and not sub_name and not iccid:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "MISSING_CAF_IDENTIFIERS",
                "reason_detail": "Row lacks MSISDN, subscriber name, and SIM ICCID.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    sheet_ref = f"{sheet_name}:" if sheet_name else ""
    parsed = {
        "source_row_number": row_number,
        "source_page_number": 0,
        "source_sheet_name": sheet_name,
        "msisdn": msisdn,
        "subscriber_name": sub_name,
        "father_or_spouse_name": clean_cell_text(fields.get("father_or_spouse_name")) or None,
        "dob": clean_cell_text(fields.get("dob")) or None,
        "address": clean_cell_text(fields.get("address")) or None,
        "identity_type": clean_cell_text(fields.get("identity_type")) or None,
        "identity_number": clean_cell_text(fields.get("identity_number")) or None,
        "sim_iccid": iccid,
        "imei_at_activation": normalize_imei_token(clean_cell_text(fields.get("imei_at_activation"))),
        "activation_date": clean_cell_text(fields.get("activation_date")) or None,
        "operator_name": clean_cell_text(fields.get("operator_name")) or None,
        "circle_name": clean_cell_text(fields.get("circle_name")) or None,
        "raw_reference": f"{rel_path}:{sheet_ref}row:{row_number}",
        "raw_row_json": {k: clean_cell_text(v) for k, v in raw_dict.items()},
    }
    return parsed, None, []


def parse_caf_file(
    file_path: Path, *, relative_path: str, chunk_size: int = 5000
) -> Iterator[TabularParseBatch]:
    """Parse CAF records from tabular exports or embedded-text CAF PDFs."""
    ext = file_path.suffix.lower()
    if ext == ".pdf":
        doc = fitz.open(str(file_path))
        batch = TabularParseBatch(
            sheet_name="",
            header_row_number=0,
            metadata={"format": "pdf", "page_count": len(doc)},
        )
        try:
            for page_idx, page in enumerate(doc, start=1):
                text = (page.get_text("text") or "").strip()
                if not text:
                    batch.rows_read += 1
                    batch.rejected_rows.append(
                        {
                            "source_row_number": 0,
                            "source_page_number": page_idx,
                            "source_sheet_name": "",
                            "reason_code": "NO_EMBEDDED_PDF_TEXT",
                            "reason_detail": "PDF page has no embedded text; run optional investigator-triggered OCR if scanned.",
                            "raw_excerpt": f"PDF page {page_idx}",
                        }
                    )
                    continue

                extracted: dict[str, str | None] = {}
                for field_name, pat in PDF_CAF_PATTERNS.items():
                    m = pat.search(text)
                    extracted[field_name] = m.group(1).strip() if m else None

                msisdn = normalize_phone_token(extracted.get("msisdn"))
                sub_name = extracted.get("subscriber_name")
                iccid = extracted.get("sim_iccid")
                batch.rows_read += 1

                if not msisdn and not sub_name and not iccid:
                    batch.rejected_rows.append(
                        {
                            "source_row_number": 0,
                            "source_page_number": page_idx,
                            "source_sheet_name": "",
                            "reason_code": "NO_CAF_FIELDS_MATCHED",
                            "reason_detail": "No structured CAF key-value fields found on PDF page.",
                            "raw_excerpt": text[:300],
                        }
                    )
                else:
                    batch.parsed_records.append(
                        {
                            "source_row_number": 0,
                            "source_page_number": page_idx,
                            "source_sheet_name": "",
                            "msisdn": msisdn,
                            "subscriber_name": sub_name,
                            "father_or_spouse_name": extracted.get("father_or_spouse_name"),
                            "dob": extracted.get("dob"),
                            "address": extracted.get("address"),
                            "identity_type": extracted.get("identity_type"),
                            "identity_number": extracted.get("identity_number"),
                            "sim_iccid": iccid,
                            "imei_at_activation": normalize_imei_token(extracted.get("imei_at_activation")),
                            "activation_date": extracted.get("activation_date"),
                            "operator_name": extracted.get("operator_name"),
                            "circle_name": extracted.get("circle_name"),
                            "raw_reference": f"{relative_path}:page:{page_idx}",
                            "raw_row_json": {k: v for k, v in extracted.items() if v},
                        }
                    )
            yield batch
        finally:
            doc.close()
        return

    yield from iter_tabular_batches(
        file_path,
        hint_keywords=CAF_HINTS,
        alias_groups=CAF_ALIASES,
        row_mapper=lambda rnum, sname, typed, raw, meta: _map_caf_row(
            rnum, sname, typed, raw, meta, rel_path=relative_path
        ),
        chunk_size=chunk_size,
    )
