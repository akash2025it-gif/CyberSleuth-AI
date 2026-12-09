"""Document text extraction and optional investigator-triggered Tesseract OCR (FR-6.1 to FR-6.5)."""

from __future__ import annotations

import io
import re
import shutil
from pathlib import Path
from typing import Any

import fitz
from PIL import Image
import pytesseract


class OCRUnavailableError(RuntimeError):
    """Raised honestly when the local Tesseract OCR binary is not installed on the workstation."""


def extract_document_pages(file_path: Path, *, relative_path: str) -> tuple[list[dict[str, Any]], bool, list[str]]:
    """
    Extract embedded text read-only from PDF or plain-text files.

    Returns (extract_rows, ocr_recommended, warnings).
    """
    ext = file_path.suffix.lower()
    warnings: list[str] = []
    extracts: list[dict[str, Any]] = []

    if ext == ".txt":
        raw_bytes = file_path.read_bytes()
        text = raw_bytes.decode("utf-8", errors="replace")
        extracts.append(
            {
                "source_page_number": 1,
                "extraction_method": "plain_text",
                "extracted_text": text,
                "ocr_confidence": None,
                "raw_reference": f"{relative_path}:page:1",
            }
        )
        return extracts, False, warnings

    if ext == ".pdf":
        doc = fitz.open(str(file_path))
        empty_pages = 0
        try:
            for page_idx, page in enumerate(doc, start=1):
                txt = (page.get_text("text") or "").strip()
                if len(re.sub(r"\s+", "", txt)) < 25:
                    empty_pages += 1
                extracts.append(
                    {
                        "source_page_number": page_idx,
                        "extraction_method": "pymupdf_text",
                        "extracted_text": txt,
                        "ocr_confidence": None,
                        "raw_reference": f"{relative_path}:page:{page_idx}",
                    }
                )
            ocr_recommended = empty_pages > 0
            if ocr_recommended:
                warnings.append(
                    f"{empty_pages} PDF page(s) appear scanned/image-only. Run optional OCR manually if required."
                )
            return extracts, ocr_recommended, warnings
        finally:
            doc.close()

    return extracts, ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}, warnings


def _mean_ocr_confidence(data: dict[str, Any]) -> float | None:
    confs = []
    for raw_c in data.get("conf", []):
        try:
            val = float(raw_c)
            if val >= 0:
                confs.append(val)
        except (TypeError, ValueError):
            continue
    if not confs:
        return None
    return round(sum(confs) / len(confs), 2)


def run_explicit_ocr_on_file(
    file_path: Path,
    *,
    relative_path: str,
    language: str = "eng",
) -> list[dict[str, Any]]:
    """
    Execute local Tesseract OCR strictly in memory on investigator instruction (never auto-run).
    Original evidence bytes are opened read-only and never modified.
    """
    tesseract_exe = shutil.which("tesseract")
    if not tesseract_exe:
        raise OCRUnavailableError(
            "Local Tesseract OCR executable was not found on PATH. Install Tesseract OCR locally to enable optional OCR."
        )
    pytesseract.pytesseract.tesseract_cmd = tesseract_exe

    ext = file_path.suffix.lower()
    results: list[dict[str, Any]] = []

    if ext in {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}:
        with Image.open(file_path) as img:
            text = pytesseract.image_to_string(img, lang=language).strip()
            data = pytesseract.image_to_data(img, lang=language, output_type=pytesseract.Output.DICT)
            results.append(
                {
                    "source_page_number": 1,
                    "extraction_method": "tesseract_ocr",
                    "extracted_text": text,
                    "ocr_confidence": _mean_ocr_confidence(data),
                    "raw_reference": f"{relative_path}:ocr:page:1",
                }
            )
        return results

    if ext == ".pdf":
        doc = fitz.open(str(file_path))
        try:
            matrix = fitz.Matrix(250 / 72, 250 / 72)
            for page_idx, page in enumerate(doc, start=1):
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                with Image.open(io.BytesIO(pix.tobytes("png"))) as img:
                    text = pytesseract.image_to_string(img, lang=language).strip()
                    data = pytesseract.image_to_data(
                        img, lang=language, output_type=pytesseract.Output.DICT
                    )
                    results.append(
                        {
                            "source_page_number": page_idx,
                            "extraction_method": "tesseract_ocr",
                            "extracted_text": text,
                            "ocr_confidence": _mean_ocr_confidence(data),
                            "raw_reference": f"{relative_path}:ocr:page:{page_idx}",
                        }
                    )
        finally:
            doc.close()
        return results

    raise ValueError(f"OCR is only supported for PDF and image evidence files (got '{ext}').")
