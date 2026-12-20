export type EvidenceCategory =
  | "cdr"
  | "ipdr"
  | "caf"
  | "bank"
  | "document"
  | "image"
  | "other"
  | "unsupported";

export interface EvidenceFileItem {
  id: string;
  case_id: string;
  relative_path: string;
  original_filename: string;
  file_extension: string;
  file_size_bytes: number;
  sha256_hash: string;
  integrity_status: "verified" | "mismatch" | "unverified" | "missing";
  detected_category: EvidenceCategory;
  confirmed_category: EvidenceCategory | null;
  processing_status:
    | "inventoried"
    | "confirmed"
    | "queued"
    | "parsed"
    | "parsed_with_warnings"
    | "failed"
    | "skipped"
    | "unsupported";
  is_selected: boolean;
  detected_header_row: number | null;
  total_rows_read: number;
  parsed_rows_count: number;
  rejected_rows_count: number;
  warning_count: number;
  warnings_json: string[] | null;
  parser_metadata_json: Record<string, unknown> | null;
  ocr_recommended: boolean;
  ocr_status: string | null;
  error_message: string | null;
  discovered_at: string;
  verified_at: string | null;
  last_parsed_at: string | null;
  intake_source?: string;
  storage_backend?: string;
  uploaded_by_id?: string | null;
  uploaded_at?: string | null;
}

export interface UploadSkippedItem {
  filename: string;
  reason: string;
  sha256_hash: string | null;
}

export interface EvidenceUploadResponse {
  case_id: string;
  uploaded_files: EvidenceFileItem[];
  skipped_duplicates: UploadSkippedItem[];
  rejected_files: UploadSkippedItem[];
}

export interface FolderScanResponse {
  case_id: string;
  folder_path: string;
  scanned_count: number;
  supported_count: number;
  unsupported_count: number;
  integrity_mismatch_count: number;
  missing_count: number;
  warnings: string[];
  files: EvidenceFileItem[];
}

export interface IntegrityVerificationResponse {
  case_id: string;
  verified_at: string;
  total_files: number;
  verified_count: number;
  mismatch_count: number;
  missing_count: number;
  results: Array<{
    file_id: string;
    relative_path: string;
    expected_sha256: string;
    observed_sha256: string | null;
    integrity_status: string;
    detail?: string | null;
  }>;
}

export interface ProcessingJobResponse {
  id: string;
  case_id: string;
  initiated_by_id: string | null;
  job_type: string;
  status: string;
  selected_file_ids_json: string[];
  completed_file_ids_json: string[];
  last_checkpoint_file_id: string | null;
  total_files: number;
  completed_files: number;
  failed_files: number;
  total_rows_read: number;
  total_parsed_rows: number;
  total_rejected_rows: number;
  total_warnings: number;
  progress_percent?: number;
  current_file_name?: string | null;
  retry_count?: number;
  error_summary: string | null;
  started_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface RejectedRowItem {
  id: string;
  source_row_number: number;
  source_page_number: number | null;
  source_sheet_name: string;
  reason_code: string;
  reason_detail: string;
  raw_excerpt: string;
  created_at: string;
}

export interface FileImportReportResponse {
  file: EvidenceFileItem;
  rejected_rows: RejectedRowItem[];
}

export type ParsedRecordType = "cdr" | "ipdr" | "caf" | "bank" | "documents";

export interface ParsedRecordsPageResponse {
  record_type: ParsedRecordType;
  total_count: number;
  page: number;
  page_size: number;
  items: Array<Record<string, unknown>>;
}

export type OcrReviewDecision = "approved" | "corrected" | "rejected_unusable";

export interface OcrStatusResponse {
  case_id: string;
  ocr_available: boolean;
  engine_name: string;
  executable_path: string | null;
  status_message: string;
  low_confidence_threshold: number;
  pending_review_count: number;
  total_ocr_pages: number;
  supported_extensions: string[];
}

export interface OcrResultResponse {
  case_id: string;
  ocr_available: boolean;
  processed_count: number;
  failed_count: number;
  pages_extracted?: number;
  failed_pages_count?: number;
  low_confidence_count?: number;
  unsupported_count?: number;
  message: string;
  files: EvidenceFileItem[];
}
