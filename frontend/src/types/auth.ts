export type UserRole = "investigating_officer" | "administrator";

export interface SetupStatus {
  requires_initial_setup: boolean;
  database_status: "connected" | "not_configured" | "unreachable";
  offline_mode: boolean;
}

export interface UserSummary {
  id: string;
  username: string;
  full_name: string;
  badge_number: string | null;
  rank_title: string | null;
  role: UserRole;
  permissions: string[];
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
}

export interface SessionSummary {
  session_id: string;
  is_locked: boolean;
  inactivity_timeout_minutes: number;
  last_activity_at: string;
  expires_at: string;
}

export interface AuthResponse {
  access_token: string;
  token_type: "bearer";
  user: UserSummary;
  session: SessionSummary;
}

export interface SessionStateResponse {
  user: UserSummary;
  session: SessionSummary;
}

export interface SystemReadiness {
  offline_mode: boolean;
  database_status: "connected" | "not_configured" | "unreachable";
  model_status: "available" | "not_installed";
  active_model_filename: string;
  inactivity_timeout_minutes: number;
}

export interface CaseBrief {
  id: string;
  crime_number: string;
  title: string;
  police_station: string;
  district: string;
  incident_date: string;
  status: string;
  evidence_folder_assigned: boolean;
  updated_at: string;
}

export interface PendingEvidenceItem {
  id: string;
  case_id: string;
  original_filename: string;
  detected_category: string;
  processing_status: string;
  error_message: string | null;
}

export interface ActivityBrief {
  id: string;
  case_id: string;
  action_type: string;
  summary: string;
  created_at: string;
}

export interface IOCommandCentreData {
  active_investigations_count: number;
  total_cases_count: number;
  pending_evidence_reviews_count: number;
  processing_warnings_count: number;
  recent_reports_count: number;
  recent_cases: CaseBrief[];
  pending_evidence_items: PendingEvidenceItem[];
  recent_activities: ActivityBrief[];
  system_readiness: SystemReadiness;
}

export interface AdminUserRow {
  id: string;
  username: string;
  full_name: string;
  badge_number: string | null;
  rank_title: string | null;
  role: UserRole;
  is_active: boolean;
  failed_login_attempts: number;
  last_login_at: string | null;
  created_at: string;
}

export interface AuditLogEntryRow {
  id: string;
  sequence_no: number;
  actor_username: string;
  actor_role: string;
  action: string;
  resource_type: string;
  resource_id: string | null;
  outcome: string;
  entry_hash: string;
  created_at: string;
}

export interface CaseActivityItem {
  id: string;
  case_id: string;
  actor_id: string;
  action_type: string;
  summary: string;
  details_json: Record<string, unknown> | null;
  created_at: string;
}

export interface CaseListItem {
  id: string;
  crime_number: string;
  incident_date: string;
  police_station: string;
  district: string;
  title: string;
  description: string;
  status: string;
  evidence_folder_path: string | null;
  reopened_count: number;
  created_at: string;
  updated_at: string;
}

export interface CaseListResponse {
  items: CaseListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface CaseDetailResponse {
  id: string;
  crime_number: string;
  incident_date: string;
  police_station: string;
  district: string;
  title: string;
  description: string;
  status: string;
  assigned_officer_id: string;
  evidence_folder_path: string | null;
  reopened_count: number;
  closed_at: string | null;
  created_at: string;
  updated_at: string;
  activities: CaseActivityItem[];
}

export interface FolderValidationResponse {
  is_valid: boolean;
  normalized_path: string;
  file_count: number;
  reason: string | null;
}

export interface AdminDashboardData {
  total_users_count: number;
  active_officers_count: number;
  active_admins_count: number;
  inactive_users_count: number;
  audit_events_count: number;
  system_settings_count: number;
  recent_users: AdminUserRow[];
  recent_audit_logs: AuditLogEntryRow[];
  system_readiness: SystemReadiness;
}
