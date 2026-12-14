import type { SourceCitationItem } from "./intelligence";

export type DocumentType =
  | "investigation_report"
  | "case_summary"
  | "request_letter"
  | "email_draft";

export type OutputFormat = "pdf" | "docx" | "txt";

export interface MissingFieldItem {
  field_name: string;
  label: string;
  required: boolean;
}

export interface SourceEvidenceHashItem {
  filename: string;
  sha256_hash: string;
  integrity_status: string;
  category: string;
}

export interface ReportPreviewPayload {
  document_type: DocumentType;
  output_format: OutputFormat;
  title?: string;
  language?: "en" | "ta" | "mixed";
  recipient_name?: string;
  recipient_designation?: string;
  recipient_organization?: string;
  recipient_email?: string;
  requested_records?: string;
  officer_designation?: string;
  investigator_notes?: string;
  subject_identifiers?: string[];
}

export interface ReportGeneratePayload extends ReportPreviewPayload {
  confirm_generation: boolean;
  acknowledge_missing_fields?: boolean;
}

export interface ReportPreviewResponse {
  case_id: string;
  crime_number: string;
  document_type: DocumentType;
  output_format: OutputFormat;
  suggested_title: string;
  next_version_number: number;
  missing_fields: MissingFieldItem[];
  ready_to_generate: boolean;
  preview_text: string;
  citations: SourceCitationItem[];
  source_evidence_hashes: SourceEvidenceHashItem[];
  mandatory_disclaimer: string;
  email_sending_disabled_notice: string | null;
}

export interface GeneratedDocumentItem {
  id: string;
  case_id: string;
  created_by_id: string | null;
  document_type: DocumentType;
  output_format: OutputFormat;
  version_number: number;
  title: string;
  language: string;
  relative_output_path: string;
  output_sha256_hash: string;
  source_evidence_hashes_json: SourceEvidenceHashItem[];
  citations_json: SourceCitationItem[];
  missing_fields_json: MissingFieldItem[];
  confirmed_by_officer: boolean;
  created_at: string;
}
