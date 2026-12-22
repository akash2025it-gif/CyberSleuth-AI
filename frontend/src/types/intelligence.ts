export interface SourceCitationItem {
  record_type: string;
  record_id: string;
  evidence_file_id?: string | null;
  filename: string;
  raw_reference: string;
  sha256_prefix?: string | null;
  fact_classification:
    | "direct_evidence"
    | "analytical_indicator"
    | "ambiguous_identity";
  excerpt: string;
  is_ocr?: boolean;
  ocr_confidence?: number | null;
  low_confidence_ocr?: boolean;
  ocr_review_status?: string | null;
}

export interface ContactFrequencyItem {
  phone_number: string;
  subscriber_name: string | null;
  identity_status: "caf_linked" | "unverified";
  total_calls: number;
  incoming_calls: number;
  outgoing_calls: number;
  other_calls: number;
  total_duration_seconds: number;
  night_calls_count: number;
  first_contact: string | null;
  last_contact: string | null;
  sample_citations: SourceCitationItem[];
}

export interface HourlyActivityBucket {
  hour: number;
  call_count: number;
  total_duration_seconds: number;
}

export interface DailyActivityBucket {
  date: string;
  call_count: number;
  night_call_count: number;
  total_duration_seconds: number;
  is_spike: boolean;
}

export interface DeviceOrIdentifierSummary {
  identifier_type: "phone" | "imei" | "imsi" | "ip_address" | "bank_account";
  value: string;
  occurrence_count: number;
  associated_entities: string[];
  ambiguity_warning: string | null;
  sample_citations: SourceCitationItem[];
}

export interface CorrelationFindingItem {
  correlation_type: string;
  classification: "direct_evidence" | "analytical_indicator";
  title: string;
  description: string;
  time_delta_seconds: number | null;
  amount_inr: string | null;
  confidence_note: string;
  citations: SourceCitationItem[];
}

export interface SubjectProfileItem {
  identifier: string;
  identifier_type: string;
  linked_names: string[];
  identity_verified: boolean;
  identity_note: string;
  linked_imeis: string[];
  linked_accounts: string[];
  total_calls: number;
  total_bank_debits_inr: string;
  total_bank_credits_inr: string;
  citations: SourceCitationItem[];
}

export interface IntelligenceOverviewResponse {
  case_id: string;
  crime_number: string;
  analysis_scope_note: string;
  completeness: {
    cdr_count: number;
    ipdr_count: number;
    caf_count: number;
    bank_count: number;
    document_extract_count: number;
    missing_sources: string[];
    warnings: string[];
  };
  window_filter: {
    start_date: string | null;
    end_date: string | null;
    start_hour: number;
    end_hour: number;
    correlation_window_minutes: number;
  };
  subject_profiles: SubjectProfileItem[];
  top_contacts: ContactFrequencyItem[];
  hourly_activity: HourlyActivityBucket[];
  daily_activity: DailyActivityBucket[];
  night_window_calls_count: number;
  night_window_citations: SourceCitationItem[];
  repeated_identifiers: DeviceOrIdentifierSummary[];
  correlations: CorrelationFindingItem[];
  financial_summary: {
    transaction_count: number;
    total_debits_inr: string;
    total_credits_inr: string;
    upi_transaction_count: number;
  };
}

export type GraphNodeType =
  | "phone"
  | "person"
  | "imei"
  | "imsi"
  | "ip_address"
  | "bank_account"
  | "transaction";

export interface GraphNodeItem {
  id: string;
  node_type: GraphNodeType;
  label: string;
  subtitle: string | null;
  degree: number;
  x: number;
  y: number;
  ambiguity_warning: string | null;
  source_records: SourceCitationItem[];
}

export interface GraphEdgeItem {
  id: string;
  source: string;
  target: string;
  edge_type: string;
  classification:
    | "direct_evidence"
    | "analytical_indicator"
    | "ambiguous_identity";
  weight: number;
  directed?: boolean;
  label: string;
  confidence_note: string;
  supporting_sources: SourceCitationItem[];
}

export interface RelationshipGraphResponse {
  case_id: string;
  crime_number: string;
  total_nodes: number;
  total_edges: number;
  nodes: GraphNodeItem[];
  edges: GraphEdgeItem[];
  ambiguity_notices: string[];
  missing_data_notice: string | null;
}

export interface InvestigationGuidanceResponse {
  case_id: string;
  crime_number: string;
  executive_summary: string;
  disclaimer: string;
  key_findings: Array<{
    category: "direct_evidence" | "analytical_indicator" | "data_gap";
    title: string;
    detail: string;
    citations: SourceCitationItem[];
  }>;
  missing_information: string[];
  next_steps: string[];
  suggested_questions: Array<{ language: string; question: string }>;
}

export interface LocalModelStatusResponse {
  offline_only: boolean;
  local_ai_backend: string;
  active_model_filename: string;
  model_file_present: boolean;
  runtime_installed: boolean;
  llm_available: boolean;
  model_sha256: string | null;
  status_message: string;
}

export interface VerifiedLegalProvisionItem {
  statute_code: string;
  statute_title: string;
  act_number: string;
  section_number: string;
  section_title: string;
  section_reference: string;
  issuing_authority: string;
  enacting_authority?: string;
  administering_ministry?: string;
  gazette_publisher?: string;
  source_publisher?: string;
  publication_version_date: string;
  commencement_date?: string;
  effective_date: string;
  verified_as_of_date?: string;
  amendment_status?: string;
  source_title: string;
  verified_provision_text: string;
  legacy_equivalents: string[];
  transition_explanation: string | null;
}

export interface LegalAssistanceResponse {
  case_id: string;
  crime_number: string;
  detected_language: "en" | "ta" | "mixed";
  legal_source_available: boolean;
  refusal_or_verification_required: boolean;
  unverified_or_missing_sections: string[];
  mandatory_disclaimer: string;
  legal_provisions: VerifiedLegalProvisionItem[];
  evidence_identified: string[];
  possible_relevance: string[];
  missing_information: string[];
  ai_commentary: string | null;
  citations: SourceCitationItem[];
  answer: string;
  prompt_injection_blocked: boolean;
  model_status: LocalModelStatusResponse;
  model_metadata: Record<string, unknown>;
}

export interface ToolExecutionTrace {
  tool_name: string;
  status: "ok" | "empty" | "error" | "blocked";
  duration_ms: number;
  summary: string;
  citations_count: number;
  inputs: Record<string, unknown>;
}

export interface InvestigationLeadItem {
  lead_id: string;
  target_key: string;
  lead_type:
    | "frequent_contact"
    | "night_communication"
    | "cross_case_match"
    | "call_before_transaction"
    | "rapid_credit_debit"
    | "repeated_round_transfer"
    | "shared_identifier"
    | "call_forwarding_indicator"
    | "activity_spike"
    | "evidence_gap";
  severity: "high" | "medium" | "low";
  finding: string;
  why_it_matters: string;
  supporting_records: string[];
  source_references: SourceCitationItem[];
  confidence_and_limitations: string;
  suggested_next_action: string;
  verification_status: "pending" | "verified" | "rejected";
  verification_notes: string | null;
  verified_by_name: string | null;
}

export interface InvestigationLeadsResponse {
  case_id: string;
  crime_number: string;
  total_leads: number;
  high_priority_count: number;
  pending_review_count: number;
  verified_count: number;
  rejected_count: number;
  disclaimer: string;
  leads: InvestigationLeadItem[];
}

export interface InvestigationChatResponse {
  case_id: string;
  crime_number: string;
  user_message_id: string;
  assistant_message_id: string;
  detected_language: "en" | "ta" | "mixed";
  answer: string;
  evidence_facts: string[];
  analytical_indicators: string[];
  hypotheses_and_gaps: string[];
  citations: SourceCitationItem[];
  tools_executed?: ToolExecutionTrace[];
  unsupported_or_insufficient: boolean;
  prompt_injection_blocked: boolean;
  model_status: LocalModelStatusResponse;
  model_metadata: Record<string, unknown>;
  legal_assistance?: LegalAssistanceResponse | null;
}

export type TimelineEvidenceType = "cdr" | "ipdr" | "bank";

export interface TimelineEventItem {
  event_id: string;
  evidence_type: TimelineEvidenceType;
  case_id: string;
  crime_number: string;
  evidence_file_id: string;
  filename: string;
  raw_reference: string;
  sha256_prefix?: string | null;
  event_timestamp: string | null;
  timestamp_raw: string | null;
  timestamp_status: "valid" | "missing_or_unparsed";
  title: string;
  summary: string;
  primary_identifier?: string | null;
  secondary_identifier?: string | null;
  details: Record<string, unknown>;
}

export interface EvidenceTimelineResponse {
  case_id: string;
  crime_number: string;
  active_source_filters: TimelineEvidenceType[];
  sort_order: "asc" | "desc";
  total_dated_events: number;
  total_undated_events: number;
  total_events: number;
  missing_timestamp_notice: string | null;
  events: TimelineEventItem[];
  undated_events: TimelineEventItem[];
}

export type FindingTargetKind = "node" | "edge" | "correlation" | "lead";
export type FindingVerificationStatus = "verified" | "rejected" | "pending";

export interface FindingVerificationUpsertRequest {
  target_key: string;
  target_kind: FindingTargetKind;
  target_label: string;
  status: FindingVerificationStatus;
  notes?: string | null;
  supporting_evidence_refs?: Array<Record<string, unknown>>;
}

export interface FindingVerificationItem {
  id: string;
  case_id: string;
  target_key: string;
  target_kind: FindingTargetKind;
  target_label: string;
  status: FindingVerificationStatus;
  notes: string | null;
  supporting_evidence_refs: Array<Record<string, unknown>>;
  verified_by_name: string;
  verified_at: string;
  updated_at: string;
}
