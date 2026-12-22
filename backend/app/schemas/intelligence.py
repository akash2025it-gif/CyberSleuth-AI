"""Pydantic schemas for Milestone 5: Evidence Intelligence, Relationship Graph, Guidance & Chat."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class SourceCitationItem(BaseModel):
    record_type: str
    record_id: str
    evidence_file_id: str | None = None
    filename: str
    raw_reference: str
    sha256_prefix: str | None = None
    fact_classification: Literal["direct_evidence", "analytical_indicator", "ambiguous_identity"] = (
        "direct_evidence"
    )
    excerpt: str
    is_ocr: bool = False
    ocr_confidence: float | None = None
    low_confidence_ocr: bool = False
    ocr_review_status: str | None = None


class ContactFrequencyItem(BaseModel):
    phone_number: str
    subscriber_name: str | None = None
    identity_status: Literal["caf_linked", "unverified"] = "unverified"
    total_calls: int
    incoming_calls: int
    outgoing_calls: int
    other_calls: int
    total_duration_seconds: int
    night_calls_count: int
    first_contact: datetime | None = None
    last_contact: datetime | None = None
    sample_citations: list[SourceCitationItem] = Field(default_factory=list)


class HourlyActivityBucket(BaseModel):
    hour: int
    call_count: int
    total_duration_seconds: int


class DailyActivityBucket(BaseModel):
    date: str
    call_count: int
    night_call_count: int
    total_duration_seconds: int
    is_spike: bool = False


class DeviceOrIdentifierSummary(BaseModel):
    identifier_type: Literal["phone", "imei", "imsi", "ip_address", "bank_account"]
    value: str
    occurrence_count: int
    associated_entities: list[str] = Field(default_factory=list)
    ambiguity_warning: str | None = None
    sample_citations: list[SourceCitationItem] = Field(default_factory=list)


class CorrelationFindingItem(BaseModel):
    correlation_type: Literal[
        "cdr_ipdr_temporal",
        "call_before_transaction",
        "rapid_credit_debit",
        "repeated_round_transfer",
        "shared_device_or_ip",
    ]
    classification: Literal["direct_evidence", "analytical_indicator"] = "analytical_indicator"
    title: str
    description: str
    time_delta_seconds: int | None = None
    amount_inr: str | None = None
    confidence_note: str
    citations: list[SourceCitationItem] = Field(default_factory=list)


class SubjectProfileItem(BaseModel):
    identifier: str
    identifier_type: str
    linked_names: list[str] = Field(default_factory=list)
    identity_verified: bool = False
    identity_note: str
    linked_imeis: list[str] = Field(default_factory=list)
    linked_accounts: list[str] = Field(default_factory=list)
    total_calls: int = 0
    total_bank_debits_inr: str = "0.00"
    total_bank_credits_inr: str = "0.00"
    citations: list[SourceCitationItem] = Field(default_factory=list)


class CaseCompletenessItem(BaseModel):
    cdr_count: int
    ipdr_count: int
    caf_count: int
    bank_count: int
    document_extract_count: int
    missing_sources: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class IntelligenceOverviewResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    analysis_scope_note: str
    completeness: CaseCompletenessItem
    window_filter: dict[str, Any]
    subject_profiles: list[SubjectProfileItem] = Field(default_factory=list)
    top_contacts: list[ContactFrequencyItem] = Field(default_factory=list)
    hourly_activity: list[HourlyActivityBucket] = Field(default_factory=list)
    daily_activity: list[DailyActivityBucket] = Field(default_factory=list)
    night_window_calls_count: int = 0
    night_window_citations: list[SourceCitationItem] = Field(default_factory=list)
    repeated_identifiers: list[DeviceOrIdentifierSummary] = Field(default_factory=list)
    correlations: list[CorrelationFindingItem] = Field(default_factory=list)
    financial_summary: dict[str, Any] = Field(default_factory=dict)


class GraphNodeItem(BaseModel):
    id: str
    node_type: Literal["phone", "person", "imei", "imsi", "ip_address", "bank_account", "transaction"]
    label: str
    subtitle: str | None = None
    degree: int = 0
    x: float = 0.0
    y: float = 0.0
    ambiguity_warning: str | None = None
    source_records: list[SourceCitationItem] = Field(default_factory=list)


class GraphEdgeItem(BaseModel):
    id: str
    source: str
    target: str
    edge_type: str
    classification: Literal["direct_evidence", "analytical_indicator", "ambiguous_identity"]
    weight: int = 1
    directed: bool = True
    label: str
    confidence_note: str
    supporting_sources: list[SourceCitationItem] = Field(default_factory=list)


class RelationshipGraphResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    total_nodes: int
    total_edges: int
    nodes: list[GraphNodeItem] = Field(default_factory=list)
    edges: list[GraphEdgeItem] = Field(default_factory=list)
    ambiguity_notices: list[str] = Field(default_factory=list)
    missing_data_notice: str | None = None


class GuidanceFindingItem(BaseModel):
    category: Literal["direct_evidence", "analytical_indicator", "data_gap"]
    title: str
    detail: str
    citations: list[SourceCitationItem] = Field(default_factory=list)


class InvestigationGuidanceResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    executive_summary: str
    disclaimer: str
    key_findings: list[GuidanceFindingItem] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)
    suggested_questions: list[dict[str, str]] = Field(default_factory=list)


class LocalModelArtifactItem(BaseModel):
    filename: str
    file_size_bytes: int
    sha256: str
    is_valid_gguf: bool
    gguf_version: int | None = None
    architecture: str | None = None
    declared_name: str | None = None
    license_name: str
    context_length: int | None = None
    is_active: bool = False
    hash_verified: bool = True
    validation_error: str | None = None


class LocalModelStatusResponse(BaseModel):
    offline_only: bool
    local_ai_backend: str
    active_model_filename: str
    model_file_present: bool
    runtime_installed: bool
    llm_available: bool
    model_sha256: str | None = None
    status_message: str
    active_model_valid_gguf: bool = False
    active_model_license: str | None = None
    active_model_architecture: str | None = None
    active_model_size_bytes: int | None = None
    gguf_version: int | None = None
    hash_verified: bool = True
    context_tokens: int = 4096
    max_generation_tokens: int = 512
    temperature: float = 0.1
    validation_error: str | None = None
    discovered_models: list[LocalModelArtifactItem] = Field(default_factory=list)


class LocalModelSelectionRequest(BaseModel):
    filename: str = Field(..., min_length=6, max_length=255)
    expected_sha256: str | None = Field(default=None, max_length=64)


class LocalModelManagementResponse(BaseModel):
    status: LocalModelStatusResponse
    models: list[LocalModelArtifactItem] = Field(default_factory=list)


class VerifiedLegalProvisionItem(BaseModel):
    statute_code: str
    statute_title: str
    act_number: str
    section_number: str
    section_title: str
    section_reference: str
    issuing_authority: str
    enacting_authority: str = "Parliament of India"
    administering_ministry: str = ""
    gazette_publisher: str = "The Gazette of India (Controller of Publications / Department of Publication)"
    source_publisher: str = "India Code Digital Repository (indiacode.nic.in), Legislative Department, Ministry of Law and Justice"
    publication_version_date: str
    commencement_date: str = ""
    effective_date: str
    verified_as_of_date: str = ""
    amendment_status: str = ""
    source_title: str
    verified_provision_text: str
    legacy_equivalents: list[str] = Field(default_factory=list)
    transition_explanation: str | None = None


class LegalAssistanceRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    language: Literal["auto", "en", "ta", "mixed"] = "auto"
    require_llm_narrative: bool = False


class LegalAssistanceResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    detected_language: Literal["en", "ta", "mixed"]
    legal_source_available: bool
    refusal_or_verification_required: bool = False
    unverified_or_missing_sections: list[str] = Field(default_factory=list)
    mandatory_disclaimer: str
    legal_provisions: list[VerifiedLegalProvisionItem] = Field(default_factory=list)
    evidence_identified: list[str] = Field(default_factory=list)
    possible_relevance: list[str] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    ai_commentary: str | None = None
    citations: list[SourceCitationItem] = Field(default_factory=list)
    answer: str
    prompt_injection_blocked: bool = False
    model_status: LocalModelStatusResponse
    model_metadata: dict[str, Any] = Field(default_factory=dict)


class InvestigationChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    language: Literal["auto", "en", "ta", "mixed"] = "auto"
    require_llm_narrative: bool = False


class ToolExecutionTrace(BaseModel):
    tool_name: str
    status: Literal["ok", "empty", "error", "blocked"] = "ok"
    duration_ms: float = 0.0
    summary: str = ""
    citations_count: int = 0
    inputs: dict[str, Any] = Field(default_factory=dict)


class ToolCatalogItem(BaseModel):
    name: str
    category: Literal[
        "telecom_profiling",
        "temporal_analysis",
        "financial_analysis",
        "correlation",
        "cross_case",
        "evidence_and_guidance",
        "document_drafting",
    ]
    description: str
    parameters: dict[str, str] = Field(default_factory=dict)
    read_only: bool = True


class ToolExecuteRequest(BaseModel):
    params: dict[str, Any] = Field(default_factory=dict)


class ToolExecutionResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    tool_name: str
    status: Literal["ok", "empty", "error", "blocked"] = "ok"
    duration_ms: float = 0.0
    summary: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    data: dict[str, Any] = Field(default_factory=dict)
    citations: list[SourceCitationItem] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class InvestigationLeadItem(BaseModel):
    lead_id: str
    target_key: str
    lead_type: Literal[
        "frequent_contact",
        "night_communication",
        "cross_case_match",
        "call_before_transaction",
        "rapid_credit_debit",
        "repeated_round_transfer",
        "shared_identifier",
        "call_forwarding_indicator",
        "activity_spike",
        "evidence_gap",
    ]
    severity: Literal["high", "medium", "low"]
    finding: str
    why_it_matters: str
    supporting_records: list[str] = Field(default_factory=list)
    source_references: list[SourceCitationItem] = Field(default_factory=list)
    confidence_and_limitations: str
    suggested_next_action: str
    verification_status: Literal["pending", "verified", "rejected"] = "pending"
    verification_notes: str | None = None
    verified_by_name: str | None = None


class InvestigationLeadsResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    total_leads: int = 0
    high_priority_count: int = 0
    pending_review_count: int = 0
    verified_count: int = 0
    rejected_count: int = 0
    disclaimer: str
    leads: list[InvestigationLeadItem] = Field(default_factory=list)


class InvestigationChatResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    user_message_id: uuid.UUID
    assistant_message_id: uuid.UUID
    detected_language: Literal["en", "ta", "mixed"]
    answer: str
    evidence_facts: list[str] = Field(default_factory=list)
    analytical_indicators: list[str] = Field(default_factory=list)
    hypotheses_and_gaps: list[str] = Field(default_factory=list)
    citations: list[SourceCitationItem] = Field(default_factory=list)
    tools_executed: list[ToolExecutionTrace] = Field(default_factory=list)
    unsupported_or_insufficient: bool = False
    prompt_injection_blocked: bool = False
    model_status: LocalModelStatusResponse
    model_metadata: dict[str, Any] = Field(default_factory=dict)
    legal_assistance: LegalAssistanceResponse | None = None


TimelineEvidenceType = Literal["cdr", "ipdr", "bank"]


class TimelineEventItem(BaseModel):
    event_id: str
    evidence_type: TimelineEvidenceType
    case_id: uuid.UUID
    crime_number: str
    evidence_file_id: uuid.UUID
    filename: str
    raw_reference: str
    sha256_prefix: str | None = None
    event_timestamp: datetime | None = None
    timestamp_raw: str | None = None
    timestamp_status: Literal["valid", "missing_or_unparsed"]
    title: str
    summary: str
    primary_identifier: str | None = None
    secondary_identifier: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class EvidenceTimelineResponse(BaseModel):
    case_id: uuid.UUID
    crime_number: str
    active_source_filters: list[TimelineEvidenceType] = Field(default_factory=list)
    sort_order: Literal["asc", "desc"] = "asc"
    total_dated_events: int = 0
    total_undated_events: int = 0
    total_events: int = 0
    missing_timestamp_notice: str | None = None
    events: list[TimelineEventItem] = Field(default_factory=list)
    undated_events: list[TimelineEventItem] = Field(default_factory=list)


FindingTargetKind = Literal["node", "edge", "correlation", "lead"]
FindingVerificationStatus = Literal["verified", "rejected", "pending"]


class FindingVerificationUpsertRequest(BaseModel):
    target_key: str = Field(..., min_length=3, max_length=256)
    target_kind: FindingTargetKind
    target_label: str = Field(..., min_length=1, max_length=256)
    status: FindingVerificationStatus
    notes: str | None = Field(default=None, max_length=2000)
    supporting_evidence_refs: list[dict[str, Any]] = Field(default_factory=list)


class FindingVerificationItem(BaseModel):
    id: uuid.UUID
    case_id: uuid.UUID
    target_key: str
    target_kind: FindingTargetKind
    target_label: str
    status: FindingVerificationStatus
    notes: str | None = None
    supporting_evidence_refs: list[dict[str, Any]] = Field(default_factory=list)
    verified_by_name: str
    verified_at: datetime
    updated_at: datetime
