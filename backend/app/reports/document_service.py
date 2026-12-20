"""Offline PDF (ReportLab), DOCX (python-docx), and Plain-Text Email Draft generation (FR-12).

Strict safeguards:
- Generates drafts locally without ever transmitting emails or calling external APIs.
- Enforces missing-field detection and explicit investigator confirmation before writing files.
- Writes immutable versioned files (v1, v2, ...) strictly inside reports_output_root/<case_id>/
  and never inside any case evidence folder.
- Embeds source evidence SHA-256 hashes, verifiable [filename:row/page] citations, and mandatory
  non-conclusive / Legal Cell disclaimers.
"""

from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from docx import Document as DocxDocument
from fastapi import HTTPException, status
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.retrieval import sanitize_untrusted_evidence_text
from app.core.config import Settings, get_settings
from app.intelligence.guidance_service import generate_investigation_guidance
from app.intelligence.verification_service import list_finding_verifications
from app.models.evidence import EvidenceFile
from app.models.reports import GeneratedDocument
from app.models.user import User
from app.schemas.intelligence import SourceCitationItem
from app.schemas.reports import (
    MissingFieldItem,
    ReportGenerateRequest,
    ReportPreviewRequest,
    ReportPreviewResponse,
    SourceEvidenceHashItem,
)
from app.services.audit_service import append_audit_log
from app.services.case_service import _get_isolated_case, _record_case_activity

MANDATORY_DOC_DISCLAIMER = (
    "MANDATORY INVESTIGATION-SUPPORT NOTICE: This document is generated strictly as an investigative "
    "support draft from locally processed case records. Analytical indicators and correlations are "
    "never proof of guilt. Any statutory or legal references must be independently verified by the "
    "Legal Cell or qualified legal authority before official submission."
)
EMAIL_OFFLINE_DRAFT_NOTICE = (
    "PLAIN-TEXT EMAIL DRAFT ONLY — NOT SENT AUTOMATICALLY. CyberSleuth AI operates offline and "
    "never connects to SMTP/mail servers. Review and send manually through authorized channels."
)


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value.strip())
    return cleaned.strip("_") or "case"


def _ensure_safe_output_dir(cfg: Settings, case_id: uuid.UUID, evidence_folder: str | None) -> Path:
    output_root = Path(cfg.reports_output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    case_out = (output_root / str(case_id)).resolve()
    try:
        case_out.relative_to(output_root)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid reports output directory configuration.",
        ) from exc

    if evidence_folder:
        ev_root = Path(evidence_folder).resolve()
        if case_out == ev_root or ev_root in case_out.parents or case_out in ev_root.parents:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reports output directory cannot overlap or reside inside read-only evidence folder.",
            )
    case_out.mkdir(parents=True, exist_ok=True)
    return case_out


def _next_version_number(
    db: Session, *, case_id: uuid.UUID, document_type: str, output_format: str
) -> int:
    current_max = db.scalar(
        select(func.max(GeneratedDocument.version_number)).where(
            GeneratedDocument.case_id == case_id,
            GeneratedDocument.document_type == document_type,
            GeneratedDocument.output_format == output_format,
        )
    )
    return int(current_max or 0) + 1


def _collect_missing_fields(
    req: ReportPreviewRequest, *, has_evidence: bool, has_description: bool
) -> list[MissingFieldItem]:
    missing: list[MissingFieldItem] = []
    if not (req.officer_designation and req.officer_designation.strip()):
        missing.append(
            MissingFieldItem(
                field_name="officer_designation",
                label="Investigating Officer Rank / Designation",
                required=True,
            )
        )
    if req.document_type in {"request_letter", "email_draft"}:
        if not (req.recipient_name and req.recipient_name.strip()):
            missing.append(
                MissingFieldItem(
                    field_name="recipient_name",
                    label="Recipient Name / Nodal Officer",
                    required=True,
                )
            )
        if not (req.recipient_organization and req.recipient_organization.strip()):
            missing.append(
                MissingFieldItem(
                    field_name="recipient_organization",
                    label="Recipient Organization / Bank / Telecom Operator",
                    required=True,
                )
            )
        if not (req.requested_records and req.requested_records.strip()):
            missing.append(
                MissingFieldItem(
                    field_name="requested_records",
                    label="Specific Records / Identifiers Requested",
                    required=True,
                )
            )
    if req.document_type == "email_draft" and not (req.recipient_email and req.recipient_email.strip()):
        missing.append(
            MissingFieldItem(
                field_name="recipient_email",
                label="Recipient Email Address (for manual copy-paste)",
                required=True,
            )
        )
    if req.document_type in {"investigation_report", "case_summary"} and not has_description:
        missing.append(
            MissingFieldItem(
                field_name="case_description",
                label="Case Summary / Brief Facts",
                required=False,
            )
        )
    if not has_evidence:
        missing.append(
            MissingFieldItem(
                field_name="parsed_evidence",
                label="Parsed Evidence Records (case currently has 0 parsed rows)",
                required=False,
            )
        )
    return missing


def _gather_case_document_context(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    req: ReportPreviewRequest,
) -> dict[str, Any]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    guidance = generate_investigation_guidance(db, case_id=case.id, officer=officer)

    ev_files = list(
        db.execute(
            select(EvidenceFile)
            .where(EvidenceFile.case_id == case.id)
            .order_by(EvidenceFile.original_filename.asc())
        )
        .scalars()
        .all()
    )
    source_hashes = [
        SourceEvidenceHashItem(
            filename=ev.original_filename,
            sha256_hash=ev.sha256_hash,
            integrity_status=ev.integrity_status,
            category=ev.confirmed_category or ev.detected_category,
        )
        for ev in ev_files
    ]

    citations: list[SourceCitationItem] = []
    seen_cit_keys: set[tuple[str, str]] = set()
    for finding in guidance.key_findings:
        for cit in finding.citations:
            k = (cit.record_type, cit.record_id)
            if k not in seen_cit_keys:
                seen_cit_keys.add(k)
                citations.append(cit)
        if len(citations) >= 20:
            break

    default_titles = {
        "investigation_report": f"Investigation Report — {case.crime_number}",
        "case_summary": f"Case Summary — {case.crime_number}",
        "request_letter": f"Official Requisition Letter — {case.crime_number}",
        "email_draft": f"Plain-Text Request Email Draft — {case.crime_number}",
    }
    suggested_title = (req.title or "").strip() or default_titles[req.document_type]
    next_ver = _next_version_number(
        db, case_id=case.id, document_type=req.document_type, output_format=req.output_format
    )
    has_evidence = len(ev_files) > 0 and len(guidance.key_findings) > 0
    missing_fields = _collect_missing_fields(
        req, has_evidence=has_evidence, has_description=bool((case.description or "").strip())
    )
    required_missing = [m for m in missing_fields if m.required]
    verifications = list_finding_verifications(db, case_id=case.id, officer=officer)

    return {
        "case": case,
        "guidance": guidance,
        "verifications": verifications,
        "source_hashes": source_hashes,
        "citations": citations,
        "suggested_title": suggested_title,
        "next_version": next_ver,
        "missing_fields": missing_fields,
        "ready_to_generate": len(required_missing) == 0,
    }


def _compose_sections(ctx: dict[str, Any], req: ReportPreviewRequest, officer: User) -> dict[str, Any]:
    case = ctx["case"]
    guidance = ctx["guidance"]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    officer_line = f"{officer.full_name} ({req.officer_designation or '[MISSING: Officer Designation]'})"
    rec_name = (req.recipient_name or "").strip() or "[MISSING: Recipient Name]"
    rec_org = (req.recipient_organization or "").strip() or "[MISSING: Recipient Organization]"
    rec_desig = (req.recipient_designation or "").strip() or "Nodal Officer / Authorized Custodian"
    rec_email = (req.recipient_email or "").strip() or "[MISSING: recipient@example.invalid]"
    requested_records = (
        (req.requested_records or "").strip()
        or "[MISSING: Specify CDR / IPDR / CAF / Bank records and date window]"
    )
    notes = sanitize_untrusted_evidence_text(req.investigator_notes, max_len=2000).cleaned_text

    findings_lines = [
        f"[{f.category.upper()}] {f.title}: {f.detail} (Sources: {', '.join(c.raw_reference for c in f.citations) or 'none'})"
        for f in guidance.key_findings
    ]
    if not findings_lines:
        findings_lines = ["No parsed evidence findings are currently available in this case."]

    identifiers_line = (
        ", ".join(req.subject_identifiers) if req.subject_identifiers else "See case evidence citations below"
    )

    body_sections: list[tuple[str, list[str]]] = [
        (
            "Case & Document Metadata",
            [
                f"Document Title: {ctx['suggested_title']} (Version v{ctx['next_version']})",
                f"Crime Number: {case.crime_number} | Police Station: {case.police_station}, {case.district}",
                f"Case Title: {case.title} | Status: {case.status}",
                f"Generated By: {officer_line} | Generated At: {now_iso}",
                f"Subject Identifiers: {identifiers_line}",
            ],
        )
    ]

    if req.document_type in {"request_letter", "email_draft"}:
        body_sections.append(
            (
                "Recipient & Requisition Particulars",
                [
                    f"To: {rec_name}, {rec_desig}",
                    f"Organization: {rec_org}",
                    *(
                        [f"Recipient Email (Manual Send Only): {rec_email}"]
                        if req.document_type == "email_draft"
                        else []
                    ),
                    f"Requested Records / Action: {requested_records}",
                ],
            )
        )

    body_sections.append(("Case Executive Summary", [guidance.executive_summary]))
    body_sections.append(("Evidence-Grounded Findings & Citations", findings_lines))

    verifications = ctx.get("verifications") or []
    if verifications:
        ver_lines = [
            f"[{v.status.upper()}] ({v.target_kind}) {v.target_label} — Reviewed by {v.verified_by_name} on {v.verified_at.strftime('%Y-%m-%d %H:%M UTC')}"
            + (f" | Notes: {v.notes}" if v.notes else "")
            for v in verifications
        ]
        body_sections.append(("Officer Verification Decisions", ver_lines))

    if notes:
        body_sections.append(("Investigator Notes", [notes]))

    if guidance.missing_information:
        body_sections.append(("Information Gaps & Caveats", list(guidance.missing_information)))

    if ctx["citations"]:
        cit_lines = [
            f"[{c.raw_reference}] (SHA-256: {c.sha256_prefix or 'n/a'}) {c.excerpt}"
            for c in ctx["citations"]
        ]
    else:
        cit_lines = ["No cited source rows attached yet."]
    body_sections.append(("Cited Source Records", cit_lines))

    if ctx["source_hashes"]:
        hash_lines = [
            f"{h.filename} | Category: {h.category} | Integrity: {h.integrity_status} | SHA-256: {h.sha256_hash}"
            for h in ctx["source_hashes"]
        ]
    else:
        hash_lines = ["No evidence files inventoried in this case yet."]
    body_sections.append(("Original Evidence SHA-256 Manifest", hash_lines))

    disclaimers = [MANDATORY_DOC_DISCLAIMER]
    if req.document_type == "email_draft":
        disclaimers.append(EMAIL_OFFLINE_DRAFT_NOTICE)
    body_sections.append(("Mandatory Disclaimers", disclaimers))

    return {
        "sections": body_sections,
        "recipient_email": rec_email,
        "subject": f"Requisition / Case Reference {case.crime_number} — {case.police_station}",
    }


def _render_plain_text(composed: dict[str, Any], req: ReportPreviewRequest) -> str:
    lines: list[str] = []
    if req.document_type == "email_draft":
        lines.extend(
            [
                "=== PLAIN-TEXT EMAIL DRAFT (OFFLINE — NOT SENT) ===",
                f"To: {composed['recipient_email']}",
                f"Subject: {composed['subject']}",
                "",
            ]
        )
    for heading, items in composed["sections"]:
        lines.append(f"## {heading}")
        for item in items:
            lines.append(f"- {item}")
        lines.append("")
    return "\n".join(lines).strip()


def _render_pdf_bytes(out_path: Path, composed: dict[str, Any], title: str) -> None:
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=A4,
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CSHeading",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#171717"),
        spaceAfter=8,
    )
    h2_style = ParagraphStyle(
        "CSSection",
        parent=styles["Heading2"],
        fontSize=11,
        textColor=colors.HexColor("#8D3939"),
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "CSBody",
        parent=styles["Normal"],
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#171717"),
    )

    story: list[Any] = [
        Paragraph("CyberSleuth AI — Local Digital Forensics &amp; Intelligence Workstation", h2_style),
        Paragraph(title.replace("&", "&amp;"), title_style),
        Spacer(1, 6),
    ]

    for heading, items in composed["sections"]:
        story.append(Paragraph(heading.replace("&", "&amp;"), h2_style))
        if heading == "Original Evidence SHA-256 Manifest" and items and "|" in items[0]:
            rows = [["Filename", "Category", "Integrity", "SHA-256 Digest"]]
            for raw in items:
                parts = [p.strip() for p in raw.split("|")]
                if len(parts) == 4:
                    safe_name = parts[0].replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    safe_sha = parts[3].replace("SHA-256:", "").strip().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                    rows.append(
                        [
                            Paragraph(safe_name, body_style),
                            parts[1].replace("Category:", "").strip(),
                            parts[2].replace("Integrity:", "").strip(),
                            Paragraph(safe_sha, body_style),
                        ]
                    )
            if len(rows) > 1:
                tbl = Table(rows, colWidths=[125, 65, 70, 240], repeatRows=1)
                tbl.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#292929")),
                            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#F5F1E8")),
                            ("FONTSIZE", (0, 0), (-1, -1), 8),
                            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#A7A196")),
                            ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ]
                    )
                )
                story.append(tbl)
                continue
        for item in items:
            safe = item.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            story.append(Paragraph(f"• {safe}", body_style))
            story.append(Spacer(1, 2))

    doc.build(story)


def _render_docx_bytes(
    out_path: Path,
    composed: dict[str, Any],
    title: str,
    template_path: str | None,
    *,
    cfg: Settings,
) -> None:
    if template_path:
        raw_t = Path(template_path)
        if raw_t.is_symlink():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Symlinked DOCX template paths are not permitted.",
            )
        t_path = raw_t.resolve()
        if not t_path.exists() or not t_path.is_file() or t_path.suffix.lower() != ".docx":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Supplied DOCX template path does not exist or is not a valid .docx file.",
            )
        restricted_roots = [
            Path(cfg.reports_output_root).resolve(),
            Path(cfg.case_workspaces_root).resolve(),
            Path(cfg.audit_export_root).resolve(),
        ]
        for root in restricted_roots:
            if t_path == root or root in t_path.parents:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Supplied DOCX template cannot reside inside restricted case, report, or audit directories.",
                )
        doc = DocxDocument(str(t_path))
    else:
        doc = DocxDocument()

    doc.add_heading("CyberSleuth AI — Digital Forensics & Investigation Workstation", level=2)
    doc.add_heading(title, level=1)

    for heading, items in composed["sections"]:
        doc.add_heading(heading, level=2)
        for item in items:
            doc.add_paragraph(item, style="List Bullet")

    doc.save(str(out_path))


def preview_case_document(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    req: ReportPreviewRequest,
) -> ReportPreviewResponse:
    """Preview document structure, missing required fields, citations, and evidence hashes."""
    ctx = _gather_case_document_context(db, case_id=case_id, officer=officer, req=req)
    composed = _compose_sections(ctx, req, officer)
    preview_text = _render_plain_text(composed, req)

    return ReportPreviewResponse(
        case_id=ctx["case"].id,
        crime_number=ctx["case"].crime_number,
        document_type=req.document_type,
        output_format=req.output_format,
        suggested_title=ctx["suggested_title"],
        next_version_number=ctx["next_version"],
        missing_fields=ctx["missing_fields"],
        ready_to_generate=ctx["ready_to_generate"],
        preview_text=preview_text,
        citations=ctx["citations"],
        source_evidence_hashes=ctx["source_hashes"],
        mandatory_disclaimer=MANDATORY_DOC_DISCLAIMER,
        email_sending_disabled_notice=(
            EMAIL_OFFLINE_DRAFT_NOTICE if req.document_type == "email_draft" else None
        ),
    )


def generate_case_document(
    db: Session,
    *,
    case_id: uuid.UUID,
    officer: User,
    req: ReportGenerateRequest,
    settings: Settings | None = None,
) -> GeneratedDocument:
    """Generate and persist an immutable versioned PDF, DOCX, or plain-text email draft."""
    if not req.confirm_generation:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit investigator confirmation (confirm_generation=true) is required.",
        )

    cfg = settings or get_settings()
    if cfg.deployment_mode == "web" and req.template_path:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Arbitrary server template_path values are disabled in web deployment mode.",
        )
    ctx = _gather_case_document_context(db, case_id=case_id, officer=officer, req=req)
    required_missing = [m for m in ctx["missing_fields"] if m.required]
    if required_missing and not req.acknowledge_missing_fields:
        missing_names = ", ".join(m.label for m in required_missing)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Missing required fields must be supplied or explicitly acknowledged: {missing_names}",
        )

    case = ctx["case"]
    case_out_dir = _ensure_safe_output_dir(cfg, case.id, case.evidence_folder_path)
    version = ctx["next_version"]
    filename = f"{_slugify(case.crime_number)}_{req.document_type}_v{version}.{req.output_format}"
    out_path = (case_out_dir / filename).resolve()
    try:
        out_path.relative_to(case_out_dir)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid generated document output path.",
        ) from exc
    if out_path.exists():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Immutable document version file '{filename}' already exists.",
        )

    composed = _compose_sections(ctx, req, officer)
    if req.output_format == "txt":
        out_path.write_text(_render_plain_text(composed, req) + "\n", encoding="utf-8")
    elif req.output_format == "pdf":
        _render_pdf_bytes(out_path, composed, ctx["suggested_title"])
    elif req.output_format == "docx":
        _render_docx_bytes(out_path, composed, ctx["suggested_title"], req.template_path, cfg=cfg)

    output_sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
    doc_record = GeneratedDocument(
        case_id=case.id,
        created_by_id=officer.id,
        document_type=req.document_type,
        output_format=req.output_format,
        version_number=version,
        title=ctx["suggested_title"],
        language=req.language,
        relative_output_path=filename,
        output_sha256_hash=output_sha,
        source_evidence_hashes_json=[h.model_dump() for h in ctx["source_hashes"]],
        citations_json=[c.model_dump() for c in ctx["citations"]],
        missing_fields_json=[m.model_dump() for m in ctx["missing_fields"]],
        confirmed_by_officer=True,
    )
    db.add(doc_record)
    db.flush()

    _record_case_activity(
        db,
        case=case,
        actor=officer,
        action_type="DOCUMENT_GENERATED",
        summary=f"Generated {req.document_type} ({req.output_format.upper()}) v{version}: {filename}",
        details={
            "document_id": str(doc_record.id),
            "document_type": req.document_type,
            "output_format": req.output_format,
            "version_number": version,
            "output_sha256_hash": output_sha,
        },
    )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="DOCUMENT_GENERATED",
        resource_type="generated_document",
        resource_id=str(doc_record.id),
        case_id=case.id,
        outcome="success",
        details={
            "document_type": req.document_type,
            "output_format": req.output_format,
            "version_number": version,
            "filename": filename,
            "output_sha256": output_sha,
            "citations_count": len(ctx["citations"]),
        },
    )
    db.commit()
    db.refresh(doc_record)
    return doc_record


def list_case_documents(
    db: Session, *, case_id: uuid.UUID, officer: User
) -> list[GeneratedDocument]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    return list(
        db.execute(
            select(GeneratedDocument)
            .where(GeneratedDocument.case_id == case.id)
            .order_by(GeneratedDocument.created_at.desc(), GeneratedDocument.version_number.desc())
        )
        .scalars()
        .all()
    )


def resolve_case_document_download(
    db: Session,
    *,
    case_id: uuid.UUID,
    doc_id: uuid.UUID,
    officer: User,
    settings: Settings | None = None,
) -> tuple[GeneratedDocument, Path]:
    case = _get_isolated_case(db, case_id=case_id, officer=officer)
    doc = db.get(GeneratedDocument, doc_id)
    if doc is None or doc.case_id != case.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found.")

    cfg = settings or get_settings()
    case_out_dir = _ensure_safe_output_dir(cfg, case.id, case.evidence_folder_path)
    raw_target = case_out_dir / doc.relative_output_path
    if raw_target.is_symlink():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.")
    target = raw_target.resolve()
    try:
        target.relative_to(case_out_dir)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid file path.") from exc
    if not target.exists() or not target.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Generated file missing on disk.")

    actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
    if actual_sha != doc.output_sha256_hash:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Generated document integrity mismatch detected (SHA-256 mismatch).",
        )
    append_audit_log(
        db,
        actor_id=officer.id,
        actor_username=officer.username,
        actor_role=officer.role,
        action="DOCUMENT_DOWNLOADED",
        resource_type="generated_document",
        resource_id=str(doc.id),
        case_id=case.id,
        outcome="success",
        details={
            "filename": target.name,
            "output_format": doc.output_format,
            "version_number": doc.version_number,
            "output_sha256": actual_sha,
        },
    )
    db.commit()
    return doc, target
