"""Call Detail Record (CDR) parser supporting CSV, XLSX, and XLS layouts with source provenance."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Iterator

from app.parsers.common import (
    CDR_HINTS,
    clean_cell_text,
    normalize_imei_token,
    normalize_phone_token,
    parse_flexible_datetime,
    parse_int_value,
)
from app.parsers.tabular import TabularParseBatch, iter_tabular_batches

CDR_ALIASES: dict[str, tuple[str, ...]] = {
    "calling_number": (
        "calling_number",
        "calling_no",
        "calling",
        "a_party",
        "a_no",
        "a_number",
        "caller",
        "caller_no",
        "calling_party",
        "msisdn_a",
    ),
    "called_number": (
        "called_number",
        "called_no",
        "called",
        "b_party",
        "b_no",
        "b_number",
        "callee",
        "callee_no",
        "called_party",
        "dialled_number",
        "msisdn_b",
    ),
    "call_datetime": (
        "call_datetime",
        "date_time",
        "timestamp",
        "call_date_time",
        "start_time",
        "datetime",
    ),
    "call_date": ("call_date", "date", "call_dt"),
    "call_time": ("call_time", "time", "call_tm"),
    "duration_seconds": (
        "duration_seconds",
        "duration",
        "dur",
        "call_duration",
        "duration_sec",
        "secs",
        "dur_s",
    ),
    "call_type": ("call_type", "type", "service_type", "direction", "toc"),
    "imei": ("imei", "imei_no", "imei_a", "handset_imei"),
    "imsi": ("imsi", "imsi_no", "imsi_a"),
    "cell_id": ("cell_id", "cellid", "first_cell_id", "first_cgid", "cgi", "lac_cell_id"),
    "tower_location": (
        "tower_location",
        "tower_address",
        "site_address",
        "location",
        "cell_site_address",
        "tower",
        "address",
    ),
}


def _parse_duration_seconds(raw: Any) -> tuple[int | None, bool]:
    if raw is None or clean_cell_text(raw) == "":
        return None, True
    text = clean_cell_text(raw)
    hhmmss = re.match(r"^(\d{1,3}):([0-5]?\d):([0-5]?\d)$", text)
    if hhmmss:
        h, m, s = int(hhmmss.group(1)), int(hhmmss.group(2)), int(hhmmss.group(3))
        return h * 3600 + m * 60 + s, True
    val = parse_int_value(raw)
    if val is None or val < 0:
        return None, False
    return val, True


def _map_cdr_row(
    row_number: int,
    sheet_name: str,
    fields: dict[str, Any],
    raw_dict: dict[str, Any],
    _meta: dict[str, Any],
    *,
    rel_path: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    def _make_excerpt() -> str:
        return json.dumps({k: clean_cell_text(v) for k, v in raw_dict.items()}, ensure_ascii=False)[:400]

    calling = normalize_phone_token(clean_cell_text(fields.get("calling_number")))
    called = normalize_phone_token(clean_cell_text(fields.get("called_number")))

    if not calling and not called:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "MISSING_PARTY_NUMBERS",
                "reason_detail": "Row has neither a calling number nor a called number.",
                "raw_excerpt": _make_excerpt(),
            },
            [],
        )

    dt_raw_val = fields.get("call_datetime")
    if dt_raw_val is None or clean_cell_text(dt_raw_val) == "":
        c_date = clean_cell_text(fields.get("call_date"))
        c_time = clean_cell_text(fields.get("call_time"))
        if c_date and c_time:
            dt_raw_val = f"{c_date} {c_time}"
        elif c_date:
            dt_raw_val = c_date

    call_dt, call_dt_raw = parse_flexible_datetime(dt_raw_val)
    if call_dt_raw and call_dt is None:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_CALL_TIMESTAMP",
                "reason_detail": f"Unparseable call timestamp '{call_dt_raw}'.",
                "raw_excerpt": _make_excerpt(),
            },
            [],
        )

    dur_raw = fields.get("duration_seconds")
    duration, dur_ok = _parse_duration_seconds(dur_raw)
    if not dur_ok:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_DURATION",
                "reason_detail": f"Invalid call duration '{clean_cell_text(dur_raw)}'.",
                "raw_excerpt": _make_excerpt(),
            },
            [],
        )

    sheet_ref = f"{sheet_name}:" if sheet_name else ""
    parsed = {
        "source_row_number": row_number,
        "source_sheet_name": sheet_name,
        "calling_number": calling,
        "called_number": called,
        "call_datetime": call_dt,
        "call_datetime_raw": call_dt_raw,
        "duration_seconds": duration,
        "call_type": clean_cell_text(fields.get("call_type")) or None,
        "imei": normalize_imei_token(clean_cell_text(fields.get("imei"))),
        "imsi": normalize_imei_token(clean_cell_text(fields.get("imsi"))),
        "cell_id": clean_cell_text(fields.get("cell_id")) or None,
        "tower_location": clean_cell_text(fields.get("tower_location")) or None,
        "raw_reference": f"{rel_path}:{sheet_ref}row:{row_number}",
        "raw_row_json": {k: clean_cell_text(v) for k, v in raw_dict.items()},
    }
    return parsed, None, []


def parse_cdr_file(
    file_path: Path, *, relative_path: str, chunk_size: int = 5000
) -> Iterator[TabularParseBatch]:
    """Stream CDR rows from CSV/XLSX/XLS with metadata-above-header handling."""
    yield from iter_tabular_batches(
        file_path,
        hint_keywords=CDR_HINTS,
        alias_groups=CDR_ALIASES,
        row_mapper=lambda rnum, sname, typed, raw, meta: _map_cdr_row(
            rnum, sname, typed, raw, meta, rel_path=relative_path
        ),
        chunk_size=chunk_size,
    )
