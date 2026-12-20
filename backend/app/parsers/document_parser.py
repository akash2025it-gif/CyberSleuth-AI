"""Document text extraction and optional investigator-triggered Tesseract OCR (FR-6.1 to FR-6.5)."""

from __future__ import annotations

import io
import math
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


SUPPORTED_OCR_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}
SUPPORTED_OCR_EXTENSIONS = SUPPORTED_OCR_IMAGE_EXTENSIONS | {".pdf"}
_LANGUAGE_RE = re.compile(r"^[A-Za-z]{2,8}(?:\+[A-Za-z]{2,8})*$")


def resolve_tesseract_executable(
    tesseract_cmd_path: Path | str | None = None,
) -> tuple[str | None, str]:
    """Locate a local Tesseract executable strictly without falling back to external APIs."""
    if tesseract_cmd_path:
        cfg_path = Path(tesseract_cmd_path)
        if cfg_path.exists() and cfg_path.is_file():
            return str(cfg_path), f"Configured local Tesseract executable found at '{cfg_path}'."
        return None, (
            f"Configured TESSERACT_CMD_PATH ('{cfg_path}') was not found on disk. "
            "Install Tesseract OCR locally or update TESSERACT_CMD_PATH."
        )

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path, f"Local Tesseract OCR executable found at '{on_path}'."
    return None, (
        "Local Tesseract OCR executable was not found on PATH. "
        "Install Tesseract OCR locally (or set TESSERACT_CMD_PATH) to enable optional OCR."
    )


def inspect_ocr_engine_status(
    tesseract_cmd_path: Path | str | None = None,
) -> dict[str, Any]:
    """Return honest read-only availability status (including installed eng/tam packs) for local OCR."""
    exe, msg = resolve_tesseract_executable(tesseract_cmd_path)
    installed_languages: list[str] = []
    if exe:
        try:
            pytesseract.pytesseract.tesseract_cmd = exe
            installed_languages = sorted(
                lang.strip().lower() for lang in pytesseract.get_languages(config="") if lang.strip()
            )
        except Exception:
            installed_languages = []
    recommended = ("eng", "tam")
    missing_recommended = [lang for lang in recommended if lang not in installed_languages]
    return {
        "ocr_available": bool(exe),
        "engine_name": "tesseract",
        "executable_path": exe,
        "installed_languages": installed_languages,
        "missing_recommended_languages": missing_recommended,
        "status_message": (
            msg
            if not exe or not missing_recommended
            else f"{msg} Missing recommended language packs: {', '.join(missing_recommended)}."
        ),
        "supported_extensions": sorted(SUPPORTED_OCR_EXTENSIONS),
    }


def _mean_ocr_confidence(data: dict[str, Any]) -> float | None:
    confs = []
    for raw_c in data.get("conf", []):
        try:
            val = float(raw_c)
            if math.isfinite(val) and 0.0 <= val <= 100.0:
                confs.append(val)
        except (TypeError, ValueError):
            continue
    if not confs:
        return None
    return round(sum(confs) / len(confs), 2)


def _validate_ocr_language(language: str) -> str:
    clean = (language or "eng").strip()
    if not _LANGUAGE_RE.match(clean):
        raise ValueError(
            "Invalid OCR language code; expected alphanumeric Tesseract code such as 'eng' or 'tam+eng'."
        )
    return clean


def _build_ocr_page_record(
    *,
    img: Image.Image,
    relative_path: str,
    page_number: int,
    language: str,
    low_confidence_threshold: float,
) -> dict[str, Any]:
    text = (pytesseract.image_to_string(img, lang=language) or "").strip()
    data = pytesseract.image_to_data(img, lang=language, output_type=pytesseract.Output.DICT)
    conf = _mean_ocr_confidence(data)
    is_low = conf is None or conf < low_confidence_threshold or not text
    return {
        "source_page_number": page_number,
        "extraction_method": "tesseract_ocr",
        "extracted_text": text,
        "ocr_confidence": conf,
        "is_low_confidence": is_low,
        "review_status": "pending_review" if is_low else "auto_cleared",
        "raw_reference": f"{relative_path}:ocr:page:{page_number}",
    }


def run_explicit_ocr_with_page_recovery(
    file_path: Path,
    *,
    relative_path: str,
    language: str = "eng",
    tesseract_cmd_path: Path | str | None = None,
    low_confidence_threshold: float = 70.0,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Execute local Tesseract OCR strictly on investigator instruction with page-level isolation.

    Original evidence bytes are read-only and never modified. Returns (extracted_pages, failed_pages).
    """
    clean_lang = _validate_ocr_language(language)
    ext = file_path.suffix.lower()
    if ext not in SUPPORTED_OCR_EXTENSIONS:
        raise ValueError(f"OCR is only supported for PDF and image evidence files (got '{ext}').")

    tesseract_exe, avail_msg = resolve_tesseract_executable(tesseract_cmd_path)
    if not tesseract_exe:
        raise OCRUnavailableError(avail_msg)
    pytesseract.pytesseract.tesseract_cmd = tesseract_exe

    results: list[dict[str, Any]] = []
    failed_pages: list[dict[str, Any]] = []

    if ext in SUPPORTED_OCR_IMAGE_EXTENSIONS:
        try:
            with Image.open(file_path) as img:
                img.load()
                results.append(
                    _build_ocr_page_record(
                        img=img,
                        relative_path=relative_path,
                        page_number=1,
                        language=clean_lang,
                        low_confidence_threshold=low_confidence_threshold,
                    )
                )
        except Exception as exc:
            failed_pages.append(
                {
                    "source_page_number": 1,
                    "reason_code": "OCR_PAGE_FAILED",
                    "reason_detail": f"OCR failed on image '{relative_path}': {exc}",
                    "raw_excerpt": f"{relative_path}:ocr:page:1",
                }
            )
        return results, failed_pages

    # PDF path: iterate page-by-page so an error on one page never aborts remaining pages.
    doc = fitz.open(str(file_path))
    try:
        matrix = fitz.Matrix(250 / 72, 250 / 72)
        for page_idx, page in enumerate(doc, start=1):
            try:
                pix = page.get_pixmap(matrix=matrix, alpha=False)
                with Image.open(io.BytesIO(pix.tobytes("png"))) as img:
                    results.append(
                        _build_ocr_page_record(
                            img=img,
                            relative_path=relative_path,
                            page_number=page_idx,
                            language=clean_lang,
                            low_confidence_threshold=low_confidence_threshold,
                        )
                    )
            except Exception as exc:
                failed_pages.append(
                    {
                        "source_page_number": page_idx,
                        "reason_code": "OCR_PAGE_FAILED",
                        "reason_detail": f"OCR failed on PDF page {page_idx} of '{relative_path}': {exc}",
                        "raw_excerpt": f"{relative_path}:ocr:page:{page_idx}",
                    }
                )
    finally:
        doc.close()
    return results, failed_pages


def run_explicit_ocr_on_file(
    file_path: Path,
    *,
    relative_path: str,
    language: str = "eng",
    tesseract_cmd_path: Path | str | None = None,
    low_confidence_threshold: float = 70.0,
) -> list[dict[str, Any]]:
    """
    Execute local Tesseract OCR strictly in memory on investigator instruction (never auto-run).
    Original evidence bytes are opened read-only and never modified.
    """
    extracted, failed = run_explicit_ocr_with_page_recovery(
        file_path,
        relative_path=relative_path,
        language=language,
        tesseract_cmd_path=tesseract_cmd_path,
        low_confidence_threshold=low_confidence_threshold,
    )
    if failed and not extracted:
        raise RuntimeError(failed[0]["reason_detail"])
    return extracted
