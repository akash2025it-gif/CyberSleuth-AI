import type {
  AdminDashboardData,
  AdminUserRow,
  AuditChainVerificationResponse,
  AuditExportResponse,
  AuditLogEntryRow,
  AuthResponse,
  CaseConversationMessageItem,
  CaseDetailResponse,
  CaseIndicatorItem,
  CaseListItem,
  CaseListResponse,
  CaseMemoryContextResponse,
  CrossCaseMatchesResponse,
  FolderValidationResponse,
  IndicatorType,
  IOCommandCentreData,
  SessionStateResponse,
  SetupStatus,
  UserRole,
  UserSummary,
} from "../types/auth";
import type {
  GeneratedDocumentItem,
  ReportGeneratePayload,
  ReportPreviewPayload,
  ReportPreviewResponse,
} from "../types/reports";
import type {
  EvidenceCategory,
  EvidenceFileItem,
  EvidenceUploadResponse,
  FileImportReportResponse,
  FolderScanResponse,
  IntegrityVerificationResponse,
  OcrResultResponse,
  OcrReviewDecision,
  OcrStatusResponse,
  ParsedRecordType,
  ParsedRecordsPageResponse,
  ProcessingJobResponse,
} from "../types/evidence";
import type {
  EvidenceTimelineResponse,
  FindingVerificationItem,
  FindingVerificationUpsertRequest,
  IntelligenceOverviewResponse,
  InvestigationChatResponse,
  InvestigationGuidanceResponse,
  InvestigationLeadsResponse,
  LegalAssistanceResponse,
  LocalModelStatusResponse,
  RelationshipGraphResponse,
} from "../types/intelligence";
import type { SystemHealth } from "../types/system";
import {
  COOKIE_SESSION_SENTINEL,
  getApiBaseUrl,
  getCsrfTokenFromCookie,
} from "./runtime";

const STATE_CHANGING_METHODS = new Set(["POST", "PUT", "PATCH", "DELETE"]);

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

function buildAuthHeaders(
  token: string | undefined,
  method: string | undefined,
  extraHeaders?: HeadersInit,
  isFormData = false,
  hasBody = false,
): Record<string, string> {
  const merged: Record<string, string> = {
    Accept: "application/json",
    ...(hasBody && !isFormData ? { "Content-Type": "application/json" } : {}),
    ...(token && token !== COOKIE_SESSION_SENTINEL
      ? { Authorization: `Bearer ${token}` }
      : {}),
    ...(extraHeaders as Record<string, string> | undefined),
  };
  const upperMethod = (method || "GET").toUpperCase();
  if (STATE_CHANGING_METHODS.has(upperMethod)) {
    const csrf = getCsrfTokenFromCookie();
    if (csrf && !merged["X-CSRF-Token"]) {
      merged["X-CSRF-Token"] = csrf;
    }
  }
  return merged;
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { token?: string } = {},
): Promise<T> {
  const { token, headers, ...rest } = options;
  const isFormData = typeof FormData !== "undefined" && rest.body instanceof FormData;
  const mergedHeaders = buildAuthHeaders(
    token,
    rest.method,
    headers,
    isFormData,
    Boolean(rest.body),
  );

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    ...rest,
    credentials: "include",
    headers: mergedHeaders,
  });

  if (response.status === 204) {
    return undefined as T;
  }

  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  if (!response.ok) {
    const detail =
      payload &&
      typeof payload === "object" &&
      "detail" in payload &&
      typeof (payload as { detail: unknown }).detail === "string"
        ? (payload as { detail: string }).detail
        : `Request failed with status ${response.status}`;
    throw new ApiError(response.status, detail);
  }

  return payload as T;
}

export function fetchSystemHealth(signal?: AbortSignal): Promise<SystemHealth> {
  return requestJson<SystemHealth>("/api/v1/health", { method: "GET", signal });
}

export function fetchSetupStatus(signal?: AbortSignal): Promise<SetupStatus> {
  return requestJson<SetupStatus>("/api/v1/auth/setup-status", {
    method: "GET",
    signal,
  });
}

export function bootstrapInitialAdmin(payload: {
  username: string;
  full_name: string;
  password: string;
  badge_number?: string;
  rank_title?: string;
  setup_token?: string;
}): Promise<UserSummary> {
  return requestJson<UserSummary>("/api/v1/auth/bootstrap-admin", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginWithCredentials(payload: {
  username: string;
  password: string;
}): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/v1/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function enterJudgeDemoApi(): Promise<AuthResponse> {
  return requestJson<AuthResponse>("/api/v1/auth/judge-demo", {
    method: "POST",
  });
}

export function fetchSessionState(token: string): Promise<SessionStateResponse> {
  return requestJson<SessionStateResponse>("/api/v1/auth/session", {
    method: "GET",
    token,
  });
}

export function lockSessionApi(token: string): Promise<SessionStateResponse> {
  return requestJson<SessionStateResponse>("/api/v1/auth/lock", {
    method: "POST",
    token,
  });
}

export function unlockSessionApi(
  token: string,
  password: string,
): Promise<SessionStateResponse> {
  return requestJson<SessionStateResponse>("/api/v1/auth/unlock", {
    method: "POST",
    token,
    body: JSON.stringify({ password }),
  });
}

export function logoutApi(token: string): Promise<void> {
  return requestJson<void>("/api/v1/auth/logout", {
    method: "POST",
    token,
  });
}

export function fetchIoCommandCentre(
  token: string,
): Promise<IOCommandCentreData> {
  return requestJson<IOCommandCentreData>("/api/v1/io/command-centre", {
    method: "GET",
    token,
  });
}

export function fetchAdminDashboard(
  token: string,
): Promise<AdminDashboardData> {
  return requestJson<AdminDashboardData>("/api/v1/admin/dashboard", {
    method: "GET",
    token,
  });
}

export function fetchAdminUsers(token: string): Promise<AdminUserRow[]> {
  return requestJson<AdminUserRow[]>("/api/v1/admin/users", {
    method: "GET",
    token,
  });
}

export function createAdminUser(
  token: string,
  payload: {
    username: string;
    full_name: string;
    password: string;
    role: UserRole;
    badge_number?: string;
    rank_title?: string;
  },
): Promise<AdminUserRow> {
  return requestJson<AdminUserRow>("/api/v1/admin/users", {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function updateAdminUserStatus(
  token: string,
  userId: string,
  isActive: boolean,
): Promise<AdminUserRow> {
  return requestJson<AdminUserRow>(`/api/v1/admin/users/${userId}/status`, {
    method: "PATCH",
    token,
    body: JSON.stringify({ is_active: isActive }),
  });
}

export function fetchAdminAuditLogs(
  token: string,
  limit = 50,
  filters?: { action?: string; actor_username?: string; outcome?: string; offset?: number },
): Promise<AuditLogEntryRow[]> {
  const qs = new URLSearchParams({ limit: String(limit) });
  if (filters?.offset) qs.set("offset", String(filters.offset));
  if (filters?.action) qs.set("action", filters.action);
  if (filters?.actor_username) qs.set("actor_username", filters.actor_username);
  if (filters?.outcome) qs.set("outcome", filters.outcome);
  return requestJson<AuditLogEntryRow[]>(
    `/api/v1/admin/audit-logs?${qs.toString()}`,
    {
      method: "GET",
      token,
    },
  );
}

export function verifyAdminAuditChainApi(
  token: string,
): Promise<AuditChainVerificationResponse> {
  return requestJson<AuditChainVerificationResponse>(
    "/api/v1/admin/audit-logs/verify",
    {
      method: "GET",
      token,
    },
  );
}

export function exportAdminAuditLogsApi(
  token: string,
  payload: {
    export_format: "csv" | "json";
    action?: string;
    actor_username?: string;
    outcome?: string;
  },
): Promise<AuditExportResponse> {
  return requestJson<AuditExportResponse>(
    "/api/v1/admin/audit-logs/export",
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function fetchCases(
  token: string,
  params: { q?: string; status?: string; page?: number; pageSize?: number } = {},
): Promise<CaseListResponse> {
  const qs = new URLSearchParams();
  if (params.q) qs.set("q", params.q);
  if (params.status && params.status !== "all") qs.set("status", params.status);
  qs.set("page", String(params.page ?? 1));
  qs.set("page_size", String(params.pageSize ?? 8));
  return requestJson<CaseListResponse>(`/api/v1/cases?${qs.toString()}`, {
    method: "GET",
    token,
  });
}

export function createCaseApi(
  token: string,
  payload: {
    crime_number: string;
    incident_date: string;
    police_station: string;
    district: string;
    title: string;
    description: string;
  },
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>("/api/v1/cases", {
    method: "POST",
    token,
    body: JSON.stringify(payload),
  });
}

export function fetchCaseDetail(
  token: string,
  caseId: string,
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>(`/api/v1/cases/${caseId}`, {
    method: "GET",
    token,
  });
}

export function updateCaseApi(
  token: string,
  caseId: string,
  payload: {
    incident_date?: string;
    police_station?: string;
    district?: string;
    title?: string;
    description?: string;
  },
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>(`/api/v1/cases/${caseId}`, {
    method: "PATCH",
    token,
    body: JSON.stringify(payload),
  });
}

export function changeCaseStatusApi(
  token: string,
  caseId: string,
  payload: { status: string; reason: string },
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>(`/api/v1/cases/${caseId}/status`, {
    method: "PATCH",
    token,
    body: JSON.stringify(payload),
  });
}

export function validateEvidenceFolderApi(
  token: string,
  caseId: string,
  folderPath: string,
): Promise<FolderValidationResponse> {
  return requestJson<FolderValidationResponse>(
    `/api/v1/cases/${caseId}/validate-folder`,
    {
      method: "POST",
      token,
      body: JSON.stringify({ folder_path: folderPath }),
    },
  );
}

export function assignEvidenceFolderApi(
  token: string,
  caseId: string,
  folderPath: string,
  confirmReassign = false,
): Promise<CaseDetailResponse> {
  return requestJson<CaseDetailResponse>(
    `/api/v1/cases/${caseId}/evidence-folder`,
    {
      method: "POST",
      token,
      body: JSON.stringify({
        folder_path: folderPath,
        confirm_reassign: confirmReassign,
      }),
    },
  );
}

export function fetchCaseMemory(
  token: string,
  caseId: string,
): Promise<CaseMemoryContextResponse> {
  return requestJson<CaseMemoryContextResponse>(
    `/api/v1/cases/${caseId}/memory`,
    {
      method: "GET",
      token,
    },
  );
}

export function postCaseMemoryMessage(
  token: string,
  caseId: string,
  payload: { role?: "user" | "assistant" | "system"; content: string; language?: string },
): Promise<CaseConversationMessageItem> {
  return requestJson<CaseConversationMessageItem>(
    `/api/v1/cases/${caseId}/memory/messages`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function fetchCaseIndicators(
  token: string,
  caseId: string,
): Promise<CaseIndicatorItem[]> {
  return requestJson<CaseIndicatorItem[]>(
    `/api/v1/cases/${caseId}/indicators`,
    {
      method: "GET",
      token,
    },
  );
}

export function createCaseIndicator(
  token: string,
  caseId: string,
  payload: {
    indicator_type: IndicatorType;
    raw_value: string;
    source_type?: string;
    source_reference: string;
  },
): Promise<CaseIndicatorItem> {
  return requestJson<CaseIndicatorItem>(
    `/api/v1/cases/${caseId}/indicators`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function fetchCrossCaseMatches(
  token: string,
  caseId: string,
): Promise<CrossCaseMatchesResponse> {
  return requestJson<CrossCaseMatchesResponse>(
    `/api/v1/cases/${caseId}/cross-case-matches`,
    {
      method: "GET",
      token,
    },
  );
}

// Milestone 4 — Evidence Inventory, SHA-256 Verification, Parsing, and Optional OCR

export function scanEvidenceFolderApi(
  token: string,
  caseId: string,
): Promise<FolderScanResponse> {
  return requestJson<FolderScanResponse>(
    `/api/v1/cases/${caseId}/evidence/scan`,
    {
      method: "POST",
      token,
    },
  );
}

export function listEvidenceFilesApi(
  token: string,
  caseId: string,
): Promise<EvidenceFileItem[]> {
  return requestJson<EvidenceFileItem[]>(
    `/api/v1/cases/${caseId}/evidence/files`,
    {
      method: "GET",
      token,
    },
  );
}

export function updateEvidenceSelectionApi(
  token: string,
  caseId: string,
  fileId: string,
  payload: { confirmed_category?: EvidenceCategory; is_selected?: boolean },
): Promise<EvidenceFileItem> {
  return requestJson<EvidenceFileItem>(
    `/api/v1/cases/${caseId}/evidence/files/${fileId}`,
    {
      method: "PATCH",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function verifyEvidenceIntegrityApi(
  token: string,
  caseId: string,
): Promise<IntegrityVerificationResponse> {
  return requestJson<IntegrityVerificationResponse>(
    `/api/v1/cases/${caseId}/evidence/verify-integrity`,
    {
      method: "POST",
      token,
    },
  );
}

export function uploadEvidenceFilesApi(
  token: string,
  caseId: string,
  files: File[],
  onProgress?: (percent: number) => void,
): Promise<EvidenceUploadResponse> {
  return new Promise((resolve, reject) => {
    const form = new FormData();
    for (const file of files) {
      form.append("files", file, file.name);
    }
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${getApiBaseUrl()}/api/v1/cases/${caseId}/evidence/upload`);
    xhr.withCredentials = true;
    xhr.setRequestHeader("Accept", "application/json");
    if (token && token !== COOKIE_SESSION_SENTINEL) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }
    const csrf = getCsrfTokenFromCookie();
    if (csrf) {
      xhr.setRequestHeader("X-CSRF-Token", csrf);
    }
    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && onProgress) {
        onProgress(Math.min(100, Math.round((evt.loaded / evt.total) * 100)));
      }
    };
    xhr.onload = () => {
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(xhr.responseText);
      } catch {
        parsed = null;
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(parsed as EvidenceUploadResponse);
      } else {
        const detail =
          parsed &&
          typeof parsed === "object" &&
          "detail" in parsed &&
          typeof (parsed as { detail: unknown }).detail === "string"
            ? (parsed as { detail: string }).detail
            : `Upload failed with status ${xhr.status}`;
        reject(new ApiError(xhr.status, detail));
      }
    };
    xhr.onerror = () => {
      reject(new ApiError(0, "Network error while uploading evidence files."));
    };
    xhr.send(form);
  });
}

export function processEvidenceApi(
  token: string,
  caseId: string,
  payload: { confirm_processing: boolean; file_ids?: string[]; async_mode?: boolean },
): Promise<ProcessingJobResponse> {
  return requestJson<ProcessingJobResponse>(
    `/api/v1/cases/${caseId}/evidence/process`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function getProcessingJobStatusApi(
  token: string,
  caseId: string,
  jobId: string,
): Promise<ProcessingJobResponse> {
  return requestJson<ProcessingJobResponse>(
    `/api/v1/cases/${caseId}/evidence/jobs/${jobId}`,
    {
      method: "GET",
      token,
    },
  );
}

export function retryProcessingJobApi(
  token: string,
  caseId: string,
  jobId: string,
): Promise<ProcessingJobResponse> {
  return requestJson<ProcessingJobResponse>(
    `/api/v1/cases/${caseId}/evidence/jobs/${jobId}/retry`,
    {
      method: "POST",
      token,
    },
  );
}

export function listProcessingJobsApi(
  token: string,
  caseId: string,
): Promise<ProcessingJobResponse[]> {
  return requestJson<ProcessingJobResponse[]>(
    `/api/v1/cases/${caseId}/evidence/jobs`,
    {
      method: "GET",
      token,
    },
  );
}

export function resumeProcessingJobApi(
  token: string,
  caseId: string,
  jobId: string,
): Promise<ProcessingJobResponse> {
  return requestJson<ProcessingJobResponse>(
    `/api/v1/cases/${caseId}/evidence/jobs/${jobId}/resume`,
    {
      method: "POST",
      token,
    },
  );
}

export function fetchFileImportReportApi(
  token: string,
  caseId: string,
  fileId: string,
): Promise<FileImportReportResponse> {
  return requestJson<FileImportReportResponse>(
    `/api/v1/cases/${caseId}/evidence/files/${fileId}/report`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchParsedRecordsApi(
  token: string,
  caseId: string,
  recordType: ParsedRecordType,
  page = 1,
  pageSize = 20,
  lowConfidenceOnly = false,
): Promise<ParsedRecordsPageResponse> {
  const qs = new URLSearchParams({
    page: String(page),
    page_size: String(pageSize),
  });
  if (lowConfidenceOnly) {
    qs.set("low_confidence_only", "true");
  }
  return requestJson<ParsedRecordsPageResponse>(
    `/api/v1/cases/${caseId}/evidence/records/${recordType}?${qs.toString()}`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchOcrStatusApi(
  token: string,
  caseId: string,
): Promise<OcrStatusResponse> {
  return requestJson<OcrStatusResponse>(
    `/api/v1/cases/${caseId}/evidence/ocr-status`,
    {
      method: "GET",
      token,
    },
  );
}

export function triggerOptionalOcrApi(
  token: string,
  caseId: string,
  payload: { confirm_ocr: boolean; file_ids: string[]; language?: string },
): Promise<OcrResultResponse> {
  return requestJson<OcrResultResponse>(
    `/api/v1/cases/${caseId}/evidence/ocr`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function reviewOcrExtractApi(
  token: string,
  caseId: string,
  extractId: string,
  payload: { decision: OcrReviewDecision; reviewed_text?: string; review_notes?: string },
): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>(
    `/api/v1/cases/${caseId}/evidence/ocr/extracts/${extractId}/review`,
    {
      method: "PATCH",
      token,
      body: JSON.stringify(payload),
    },
  );
}

// Milestone 5 — Intelligence Analysis, Relationship Graph, Guidance & Grounded Chat

export function fetchIntelligenceOverviewApi(
  token: string,
  caseId: string,
  params?: {
    startHour?: number;
    endHour?: number;
    windowMinutes?: number;
    startDate?: string;
    endDate?: string;
  },
): Promise<IntelligenceOverviewResponse> {
  const qs = new URLSearchParams();
  if (params?.startHour !== undefined) qs.set("start_hour", String(params.startHour));
  if (params?.endHour !== undefined) qs.set("end_hour", String(params.endHour));
  if (params?.windowMinutes !== undefined)
    qs.set("window_minutes", String(params.windowMinutes));
  if (params?.startDate) qs.set("start_date", params.startDate);
  if (params?.endDate) qs.set("end_date", params.endDate);
  const query = qs.toString();
  return requestJson<IntelligenceOverviewResponse>(
    `/api/v1/cases/${caseId}/intelligence/overview${query ? `?${query}` : ""}`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchRelationshipGraphApi(
  token: string,
  caseId: string,
  params?: {
    nodeTypes?: string[];
    classification?: string;
    minWeight?: number;
    q?: string;
  },
): Promise<RelationshipGraphResponse> {
  const qs = new URLSearchParams();
  if (params?.nodeTypes && params.nodeTypes.length > 0) {
    qs.set("node_types", params.nodeTypes.join(","));
  }
  if (params?.classification) qs.set("classification", params.classification);
  if (params?.minWeight) qs.set("min_weight", String(params.minWeight));
  if (params?.q) qs.set("q", params.q);
  const query = qs.toString();
  return requestJson<RelationshipGraphResponse>(
    `/api/v1/cases/${caseId}/intelligence/graph${query ? `?${query}` : ""}`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchInvestigationGuidanceApi(
  token: string,
  caseId: string,
): Promise<InvestigationGuidanceResponse> {
  return requestJson<InvestigationGuidanceResponse>(
    `/api/v1/cases/${caseId}/intelligence/guidance`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchLocalModelStatusApi(
  token: string,
  caseId: string,
): Promise<LocalModelStatusResponse> {
  return requestJson<LocalModelStatusResponse>(
    `/api/v1/cases/${caseId}/intelligence/model-status`,
    {
      method: "GET",
      token,
    },
  );
}

export function sendInvestigationChatApi(
  token: string,
  caseId: string,
  payload: {
    question: string;
    language?: "auto" | "en" | "ta" | "mixed";
    require_llm_narrative?: boolean;
  },
): Promise<InvestigationChatResponse> {
  return requestJson<InvestigationChatResponse>(
    `/api/v1/cases/${caseId}/intelligence/chat`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function sendLegalAssistanceApi(
  token: string,
  caseId: string,
  payload: {
    question: string;
    language?: "auto" | "en" | "ta" | "mixed";
    require_llm_narrative?: boolean;
  },
): Promise<LegalAssistanceResponse> {
  return requestJson<LegalAssistanceResponse>(
    `/api/v1/cases/${caseId}/intelligence/legal-assistance`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function fetchEvidenceTimelineApi(
  token: string,
  caseId: string,
  params?: {
    sourceTypes?: string[];
    includeUndated?: boolean;
    startDate?: string;
    endDate?: string;
    sortOrder?: "asc" | "desc";
    limit?: number;
    offset?: number;
  },
): Promise<EvidenceTimelineResponse> {
  const qs = new URLSearchParams();
  if (params?.sourceTypes && params.sourceTypes.length > 0) {
    qs.set("source_types", params.sourceTypes.join(","));
  }
  if (params?.includeUndated !== undefined) {
    qs.set("include_undated", String(params.includeUndated));
  }
  if (params?.startDate) qs.set("start_date", params.startDate);
  if (params?.endDate) qs.set("end_date", params.endDate);
  if (params?.sortOrder) qs.set("sort_order", params.sortOrder);
  if (params?.limit) qs.set("limit", String(params.limit));
  if (params?.offset !== undefined) qs.set("offset", String(params.offset));
  const query = qs.toString();
  return requestJson<EvidenceTimelineResponse>(
    `/api/v1/cases/${caseId}/intelligence/timeline${query ? `?${query}` : ""}`,
    {
      method: "GET",
      token,
    },
  );
}

// Milestone 7 — Reports, Letters, Email Drafts (FR-12)

export function previewCaseReportApi(
  token: string,
  caseId: string,
  payload: ReportPreviewPayload,
): Promise<ReportPreviewResponse> {
  return requestJson<ReportPreviewResponse>(
    `/api/v1/cases/${caseId}/reports/preview`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function generateCaseReportApi(
  token: string,
  caseId: string,
  payload: ReportGeneratePayload,
): Promise<GeneratedDocumentItem> {
  return requestJson<GeneratedDocumentItem>(
    `/api/v1/cases/${caseId}/reports/generate`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}

export function listCaseDocumentsApi(
  token: string,
  caseId: string,
): Promise<GeneratedDocumentItem[]> {
  return requestJson<GeneratedDocumentItem[]>(
    `/api/v1/cases/${caseId}/reports`,
    {
      method: "GET",
      token,
    },
  );
}

export async function downloadCaseDocumentBlobApi(
  token: string,
  caseId: string,
  docId: string,
): Promise<Blob> {
  const res = await fetch(
    `${getApiBaseUrl()}/api/v1/cases/${caseId}/reports/${docId}/download`,
    {
      method: "GET",
      credentials: "include",
      headers: buildAuthHeaders(token, "GET"),
    },
  );
  if (!res.ok) {
    throw new Error(`Failed to download document (${res.status}).`);
  }
  return res.blob();
}

export function openSampleUpiFraudCaseApi(token: string): Promise<CaseListItem> {
  return requestJson<CaseListItem>("/api/v1/cases/sample-upi-fraud", {
    method: "POST",
    token,
  });
}

export function fetchInvestigationLeadsApi(
  token: string,
  caseId: string,
): Promise<InvestigationLeadsResponse> {
  return requestJson<InvestigationLeadsResponse>(
    `/api/v1/cases/${caseId}/intelligence/leads`,
    {
      method: "GET",
      token,
    },
  );
}

export function fetchFindingVerificationsApi(
  token: string,
  caseId: string,
): Promise<FindingVerificationItem[]> {
  return requestJson<FindingVerificationItem[]>(
    `/api/v1/cases/${caseId}/intelligence/verifications`,
    {
      method: "GET",
      token,
    },
  );
}

export function saveFindingVerificationApi(
  token: string,
  caseId: string,
  payload: FindingVerificationUpsertRequest,
): Promise<FindingVerificationItem> {
  return requestJson<FindingVerificationItem>(
    `/api/v1/cases/${caseId}/intelligence/verifications`,
    {
      method: "POST",
      token,
      body: JSON.stringify(payload),
    },
  );
}
