"""IP Detail Record (IPDR) parser with IP validation, NAT support, and source traceability."""

from __future__ import annotations

import ipaddress
import json
from pathlib import Path
from typing import Any, Iterator

from app.parsers.common import (
    IPDR_HINTS,
    clean_cell_text,
    parse_flexible_datetime,
    parse_int_value,
)
from app.parsers.tabular import TabularParseBatch, iter_tabular_batches

IPDR_ALIASES: dict[str, tuple[str, ...]] = {
    "source_ip": ("source_ip", "src_ip", "private_ip", "lan_ip", "user_ip", "internal_ip"),
    "destination_ip": ("destination_ip", "dst_ip", "dest_ip", "remote_ip", "target_ip"),
    "source_port": ("source_port", "src_port", "private_port"),
    "destination_port": ("destination_port", "dst_port", "dest_port", "remote_port"),
    "public_ip": ("public_ip", "nat_ip", "translated_ip", "public_source_ip"),
    "nat_info": ("nat_info", "nat_port", "nat_translation", "cg_nat", "nat_details"),
    "protocol": ("protocol", "proto"),
    "session_start": ("session_start", "start_time", "session_start_time", "login_time", "timestamp"),
    "session_end": ("session_end", "end_time", "session_end_time", "logout_time"),
    "data_volume_bytes": ("data_volume_bytes", "data_volume", "total_bytes", "bytes", "volume"),
    "uplink_bytes": ("uplink_bytes", "upload_bytes", "tx_bytes"),
    "downlink_bytes": ("downlink_bytes", "download_bytes", "rx_bytes"),
    "subscriber_id": ("subscriber_id", "msisdn", "imsi", "user_id", "username"),
}


def _validate_optional_ip(raw: Any) -> tuple[str | None, bool]:
    text = clean_cell_text(raw)
    if not text:
        return None, True
    try:
        ip_obj = ipaddress.ip_address(text)
        return str(ip_obj), True
    except ValueError:
        return None, False


def _validate_optional_port(raw: Any) -> tuple[int | None, bool]:
    if raw is None or clean_cell_text(raw) == "":
        return None, True
    val = parse_int_value(raw)
    if val is None or val < 0 or val > 65535:
        return None, False
    return val, True


def _map_ipdr_row(
    row_number: int,
    sheet_name: str,
    fields: dict[str, Any],
    raw_dict: dict[str, Any],
    _meta: dict[str, Any],
    *,
    rel_path: str,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]]:
    excerpt = json.dumps({k: clean_cell_text(v) for k, v in raw_dict.items()}, ensure_ascii=False)[:400]

    src_ip, src_ok = _validate_optional_ip(fields.get("source_ip"))
    dst_ip, dst_ok = _validate_optional_ip(fields.get("destination_ip"))
    pub_ip, pub_ok = _validate_optional_ip(fields.get("public_ip"))

    if not src_ok or not dst_ok or not pub_ok:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_IP_ADDRESS",
                "reason_detail": "Row contains an invalid IPv4/IPv6 address.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    if not src_ip and not dst_ip and not pub_ip:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "MISSING_IP_ENDPOINTS",
                "reason_detail": "Row has no valid source, destination, or public IP address.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    src_port, sp_ok = _validate_optional_port(fields.get("source_port"))
    dst_port, dp_ok = _validate_optional_port(fields.get("destination_port"))
    if not sp_ok or not dp_ok:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_PORT",
                "reason_detail": "Port value out of 0..65535 range.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    s_start, s_start_raw = parse_flexible_datetime(fields.get("session_start"))
    if s_start_raw and s_start is None:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_SESSION_TIMESTAMP",
                "reason_detail": f"Unparseable session_start '{s_start_raw}'.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    s_end, s_end_raw = parse_flexible_datetime(fields.get("session_end"))
    if s_end_raw and s_end is None:
        return (
            None,
            {
                "source_row_number": row_number,
                "source_sheet_name": sheet_name,
                "reason_code": "INVALID_SESSION_TIMESTAMP",
                "reason_detail": f"Unparseable session_end '{s_end_raw}'.",
                "raw_excerpt": excerpt,
            },
            [],
        )

    vol = parse_int_value(fields.get("data_volume_bytes"))
    if vol is None:
        up = parse_int_value(fields.get("uplink_bytes")) or 0
        down = parse_int_value(fields.get("downlink_bytes")) or 0
        if fields.get("uplink_bytes") is not None or fields.get("downlink_bytes") is not None:
            vol = up + down

    sheet_ref = f"{sheet_name}:" if sheet_name else ""
    parsed = {
        "source_row_number": row_number,
        "source_sheet_name": sheet_name,
        "source_ip": src_ip,
        "destination_ip": dst_ip,
        "source_port": src_port,
        "destination_port": dst_port,
        "public_ip": pub_ip,
        "nat_info": clean_cell_text(fields.get("nat_info")) or None,
        "protocol": clean_cell_text(fields.get("protocol")) or None,
        "session_start": s_start,
        "session_end": s_end,
        "session_start_raw": s_start_raw,
        "data_volume_bytes": vol,
        "subscriber_id": clean_cell_text(fields.get("subscriber_id")) or None,
        "raw_reference": f"{rel_path}:{sheet_ref}row:{row_number}",
        "raw_row_json": {k: clean_cell_text(v) for k, v in raw_dict.items()},
    }
    return parsed, None, []


def parse_ipdr_file(
    file_path: Path, *, relative_path: str, chunk_size: int = 5000
) -> Iterator[TabularParseBatch]:
    """Stream IPDR rows from CSV/XLSX/XLS with NAT and port validation."""
    yield from iter_tabular_batches(
        file_path,
        hint_keywords=IPDR_HINTS,
        alias_groups=IPDR_ALIASES,
        row_mapper=lambda rnum, sname, typed, raw, meta: _map_ipdr_row(
            rnum, sname, typed, raw, meta, rel_path=relative_path
        ),
        chunk_size=chunk_size,
    )
