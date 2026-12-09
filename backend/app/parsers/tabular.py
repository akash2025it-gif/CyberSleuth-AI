"""Streaming read-only tabular (CSV/TSV/TXT/XLSX/XLS) reader with metadata-above-header detection."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterator

import openpyxl
import xlrd

from app.parsers.common import clean_cell_text, detect_header_row


@dataclass
class TabularParseBatch:
    """Chunked output yielded during streaming file parsing."""

    sheet_name: str
    header_row_number: int
    metadata: dict[str, Any]
    parsed_records: list[dict[str, Any]] = field(default_factory=list)
    rejected_rows: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rows_read: int = 0


def resolve_column_aliases(
    headers: list[str], alias_groups: dict[str, tuple[str, ...]]
) -> dict[str, int]:
    """Map canonical field names to column indices using exact and substring alias matching."""
    mapping: dict[str, int] = {}
    used_indices: set[int] = set()

    # Exact alias match first
    for canonical, aliases in alias_groups.items():
        for idx, header in enumerate(headers):
            if idx in used_indices:
                continue
            if header in aliases:
                mapping[canonical] = idx
                used_indices.add(idx)
                break

    # Substring fallback for remaining unmapped fields
    for canonical, aliases in alias_groups.items():
        if canonical in mapping:
            continue
        for idx, header in enumerate(headers):
            if idx in used_indices:
                continue
            if any(alias in header for alias in aliases if len(alias) >= 4):
                mapping[canonical] = idx
                used_indices.add(idx)
                break

    return mapping


def _iter_csv_sheet(file_path: Path) -> Iterator[tuple[str, Iterator[tuple[int, list[Any]]]]]:
    ext = file_path.suffix.lower()
    chosen_encoding = "latin-1"
    sample_bytes = file_path.read_bytes()[:65_536]
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            sample_bytes.decode(enc)
            chosen_encoding = enc
            break
        except UnicodeDecodeError:
            continue

    sample_text = sample_bytes.decode(chosen_encoding, errors="replace")
    delimiter = "\t" if ext == ".tsv" else ","
    sample_lines = "\n".join(sample_text.splitlines()[:12])
    if ext in {".csv", ".txt"} and sample_lines:
        try:
            delimiter = csv.Sniffer().sniff(sample_lines, delimiters=",;\t|").delimiter
        except csv.Error:
            if ";" in sample_lines and "," not in sample_lines:
                delimiter = ";"
            elif "|" in sample_lines and "," not in sample_lines:
                delimiter = "|"

    def _row_gen() -> Iterator[tuple[int, list[Any]]]:
        with file_path.open("r", encoding=chosen_encoding, errors="replace", newline="") as handle:
            reader = csv.reader(handle, delimiter=delimiter)
            for row_idx, row in enumerate(reader, start=1):
                yield row_idx, list(row)

    yield "", _row_gen()


def _iter_xlsx_sheets(file_path: Path) -> Iterator[tuple[str, Iterator[tuple[int, list[Any]]]]]:
    wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
    try:
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]

            def _gen(worksheet=ws) -> Iterator[tuple[int, list[Any]]]:
                for row_idx, row in enumerate(worksheet.iter_rows(values_only=True), start=1):
                    yield row_idx, list(row)

            yield sheet_name, _gen()
    finally:
        wb.close()


def _iter_xls_sheets(file_path: Path) -> Iterator[tuple[str, Iterator[tuple[int, list[Any]]]]]:
    wb = xlrd.open_workbook(str(file_path), on_demand=True)
    try:
        for idx in range(wb.nsheets):
            sheet = wb.sheet_by_index(idx)
            if sheet.nrows == 0:
                continue

            def _gen(s=sheet, book_datemode=wb.datemode) -> Iterator[tuple[int, list[Any]]]:
                for r in range(s.nrows):
                    row_vals: list[Any] = []
                    for c in range(s.ncols):
                        cell = s.cell(r, c)
                        if cell.ctype == xlrd.XL_CELL_DATE:
                            try:
                                dt = xlrd.xldate_as_datetime(cell.value, book_datemode)
                                row_vals.append(dt.replace(tzinfo=timezone.utc))
                            except Exception:
                                row_vals.append(cell.value)
                        else:
                            row_vals.append(cell.value)
                    yield r + 1, row_vals

            yield sheet.name, _gen()
    finally:
        wb.release_resources()


def iter_tabular_batches(
    file_path: Path,
    *,
    hint_keywords: set[str],
    alias_groups: dict[str, tuple[str, ...]],
    row_mapper: Callable[
        [int, str, dict[str, Any], dict[str, Any], dict[str, Any]],
        tuple[dict[str, Any] | None, dict[str, Any] | None, list[str]],
    ],
    chunk_size: int = 5000,
) -> Iterator[TabularParseBatch]:
    """
    Stream a CSV/TSV/TXT/XLSX/XLS file in chunks, detecting metadata above headers
    and invoking `row_mapper` on every non-empty data row.
    """
    ext = file_path.suffix.lower()
    if ext in {".csv", ".tsv", ".txt"}:
        sheets = _iter_csv_sheet(file_path)
    elif ext == ".xlsx":
        sheets = _iter_xlsx_sheets(file_path)
    elif ext == ".xls":
        sheets = _iter_xls_sheets(file_path)
    else:
        raise ValueError(f"Unsupported tabular format: {ext}")

    for sheet_name, row_iter in sheets:
        buffered_head: list[tuple[int, list[Any]]] = []
        for _ in range(40):
            try:
                buffered_head.append(next(row_iter))
            except StopIteration:
                break

        if not buffered_head:
            continue

        head_str_rows = [
            (rnum, [clean_cell_text(v) for v in vals]) for rnum, vals in buffered_head
        ]
        header_idx, headers, meta = detect_header_row(head_str_rows, hint_keywords)
        col_map = resolve_column_aliases(headers, alias_groups)
        meta["sheet_name"] = sheet_name
        meta["mapped_columns"] = sorted(col_map.keys())
        meta["unmapped_columns"] = [
            h for i, h in enumerate(headers) if i not in set(col_map.values())
        ]

        header_row_num = int(meta["header_row_number"])
        warnings: list[str] = []
        if not col_map:
            warnings.append(
                f"Sheet '{sheet_name or 'default'}': no expected column headers matched; rows may fail validation."
            )

        batch = TabularParseBatch(
            sheet_name=sheet_name,
            header_row_number=header_row_num,
            metadata=meta,
            warnings=warnings,
        )

        def _process_raw_row(rnum: int, raw_vals: list[Any]) -> None:
            nonlocal batch
            cleaned_vals = [clean_cell_text(v) for v in raw_vals]
            if not any(cleaned_vals):
                return  # blank spacer line is not an applicable data row

            raw_dict: dict[str, Any] = {}
            typed_fields: dict[str, Any] = {}
            for col_i, h in enumerate(headers):
                raw_dict[h] = raw_vals[col_i] if col_i < len(raw_vals) else None
            for canonical, col_i in col_map.items():
                typed_fields[canonical] = raw_vals[col_i] if col_i < len(raw_vals) else None

            batch.rows_read += 1
            parsed, rejected, row_warns = row_mapper(
                rnum, sheet_name, typed_fields, raw_dict, meta
            )
            if row_warns:
                batch.warnings.extend(row_warns)
            if parsed is not None:
                batch.parsed_records.append(parsed)
            elif rejected is not None:
                batch.rejected_rows.append(rejected)

        for rnum, raw_vals in buffered_head[header_idx + 1 :]:
            _process_raw_row(rnum, raw_vals)
            if len(batch.parsed_records) + len(batch.rejected_rows) >= chunk_size:
                yield batch
                batch = TabularParseBatch(
                    sheet_name=sheet_name,
                    header_row_number=header_row_num,
                    metadata=meta,
                )

        for rnum, raw_vals in row_iter:
            _process_raw_row(rnum, raw_vals)
            if len(batch.parsed_records) + len(batch.rejected_rows) >= chunk_size:
                yield batch
                batch = TabularParseBatch(
                    sheet_name=sheet_name,
                    header_row_number=header_row_num,
                    metadata=meta,
                )

        if batch.rows_read > 0 or batch.warnings or buffered_head:
            yield batch
