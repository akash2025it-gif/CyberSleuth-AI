"""Investigating Officer Intelligence, Graph, Guidance, and Grounded Chat endpoints."""

from __future__ import annotations

import uuid
from datetime import date

from typing import Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.ai.chat_service import ask_investigation_chat
from app.ai.investigation_tools import execute_investigation_tool, list_tool_catalog
from app.ai.legal_service import answer_legal_assistance_query
from app.ai.local_llm import inspect_local_model_status, resolve_effective_model_settings
from app.api.deps import require_permission
from app.core.config import Settings, get_settings
from app.core.rbac import Permission
from app.db.session import get_db
from app.intelligence.analysis_service import compute_case_intelligence_overview
from app.intelligence.graph_service import build_case_relationship_graph
from app.intelligence.guidance_service import generate_investigation_guidance
from app.intelligence.leads_service import build_investigation_leads
from app.intelligence.timeline_service import build_unified_evidence_timeline
from app.intelligence.verification_service import (
    list_finding_verifications,
    upsert_finding_verification,
)
from app.models.user import User, UserSession
from app.schemas.intelligence import (
    EvidenceTimelineResponse,
    FindingVerificationItem,
    FindingVerificationUpsertRequest,
    IntelligenceOverviewResponse,
    InvestigationChatRequest,
    InvestigationChatResponse,
    InvestigationLeadsResponse,
    LegalAssistanceRequest,
    LegalAssistanceResponse,
    InvestigationGuidanceResponse,
    LocalModelStatusResponse,
    RelationshipGraphResponse,
    ToolCatalogItem,
    ToolExecuteRequest,
    ToolExecutionResponse,
)

router = APIRouter(prefix="/cases/{case_id}/intelligence", tags=["intelligence"])


@router.get("/overview", response_model=IntelligenceOverviewResponse)
def get_intelligence_overview(
    case_id: uuid.UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    start_hour: int = Query(default=22, ge=0, le=23),
    end_hour: int = Query(default=5, ge=0, le=23),
    window_minutes: int = Query(default=30, ge=1, le=240),
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> IntelligenceOverviewResponse:
    officer, _ = auth_ctx
    return compute_case_intelligence_overview(
        db,
        case_id=case_id,
        officer=officer,
        start_date=start_date,
        end_date=end_date,
        start_hour=start_hour,
        end_hour=end_hour,
        correlation_window_minutes=window_minutes,
    )


@router.get("/graph", response_model=RelationshipGraphResponse)
def get_relationship_graph(
    case_id: uuid.UUID,
    node_types: str | None = None,
    classification: str = Query(default="all"),
    min_weight: int = Query(default=1, ge=1, le=100),
    q: str | None = None,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> RelationshipGraphResponse:
    officer, _ = auth_ctx
    parsed_types = (
        {t.strip() for t in node_types.split(",") if t.strip()}
        if node_types
        else None
    )
    return build_case_relationship_graph(
        db,
        case_id=case_id,
        officer=officer,
        node_types=parsed_types,
        classification_filter=classification,
        min_weight=min_weight,
        search_query=q,
    )


@router.get("/guidance", response_model=InvestigationGuidanceResponse)
def get_investigation_guidance(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> InvestigationGuidanceResponse:
    officer, _ = auth_ctx
    return generate_investigation_guidance(db, case_id=case_id, officer=officer)


@router.get("/timeline", response_model=EvidenceTimelineResponse)
def get_unified_evidence_timeline(
    case_id: uuid.UUID,
    source_types: str | None = None,
    include_undated: bool = True,
    start_date: date | None = None,
    end_date: date | None = None,
    sort_order: Literal["asc", "desc"] = Query(default="asc"),
    limit: int = Query(default=250, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> EvidenceTimelineResponse:
    officer, _ = auth_ctx
    return build_unified_evidence_timeline(
        db,
        case_id=case_id,
        officer=officer,
        source_types=source_types,
        include_undated=include_undated,
        start_date=start_date,
        end_date=end_date,
        sort_order=sort_order,
        limit=limit,
        offset=offset,
    )


@router.get("/model-status", response_model=LocalModelStatusResponse)
def get_local_model_status(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INVESTIGATION_CHAT)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LocalModelStatusResponse:
    from app.services.case_service import _get_isolated_case

    officer, _ = auth_ctx
    _get_isolated_case(db, case_id=case_id, officer=officer)
    effective_cfg = resolve_effective_model_settings(db, settings)
    return inspect_local_model_status(effective_cfg)


@router.post("/chat", response_model=InvestigationChatResponse)
def post_investigation_chat(
    case_id: uuid.UUID,
    payload: InvestigationChatRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INVESTIGATION_CHAT)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> InvestigationChatResponse:
    officer, _ = auth_ctx
    return ask_investigation_chat(
        db,
        case_id=case_id,
        officer=officer,
        question=payload.question,
        language=payload.language,
        require_llm_narrative=payload.require_llm_narrative,
        settings=settings,
    )


@router.post("/legal-assistance", response_model=LegalAssistanceResponse)
def post_legal_assistance(
    case_id: uuid.UUID,
    payload: LegalAssistanceRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INVESTIGATION_CHAT)
    ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> LegalAssistanceResponse:
    officer, _ = auth_ctx
    return answer_legal_assistance_query(
        db,
        case_id=case_id,
        officer=officer,
        question=payload.question,
        language=payload.language,
        require_llm_narrative=payload.require_llm_narrative,
        settings=settings,
    )


@router.get("/leads", response_model=InvestigationLeadsResponse)
def get_investigation_leads(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> InvestigationLeadsResponse:
    officer, _ = auth_ctx
    return build_investigation_leads(db, case_id=case_id, officer=officer)


@router.get("/tools", response_model=list[ToolCatalogItem])
def get_investigation_tools(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INVESTIGATION_CHAT)
    ),
    db: Session = Depends(get_db),
) -> list[ToolCatalogItem]:
    from app.services.case_service import _get_isolated_case

    officer, _ = auth_ctx
    _get_isolated_case(db, case_id=case_id, officer=officer)
    return list_tool_catalog()


@router.post("/tools/{tool_name}", response_model=ToolExecutionResponse)
def post_execute_investigation_tool(
    case_id: uuid.UUID,
    tool_name: str,
    payload: ToolExecuteRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INVESTIGATION_CHAT)
    ),
    db: Session = Depends(get_db),
) -> ToolExecutionResponse:
    officer, _ = auth_ctx
    return execute_investigation_tool(
        db,
        case_id=case_id,
        officer=officer,
        tool_name=tool_name,
        params=payload.params,
        record_audit=True,
    )


@router.get("/verifications", response_model=list[FindingVerificationItem])
def get_finding_verifications(
    case_id: uuid.UUID,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> list[FindingVerificationItem]:
    officer, _ = auth_ctx
    return list_finding_verifications(db, case_id=case_id, officer=officer)


@router.post("/verifications", response_model=FindingVerificationItem)
def post_finding_verification(
    case_id: uuid.UUID,
    payload: FindingVerificationUpsertRequest,
    auth_ctx: tuple[User, UserSession] = Depends(
        require_permission(Permission.INTELLIGENCE_ANALYSIS)
    ),
    db: Session = Depends(get_db),
) -> FindingVerificationItem:
    officer, _ = auth_ctx
    return upsert_finding_verification(
        db,
        case_id=case_id,
        officer=officer,
        payload=payload,
    )
