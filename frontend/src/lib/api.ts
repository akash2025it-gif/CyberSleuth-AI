import type {
  AdminDashboardData,
  AdminUserRow,
  AuditLogEntryRow,
  AuthResponse,
  IOCommandCentreData,
  SessionStateResponse,
  SetupStatus,
  UserRole,
  UserSummary,
} from "../types/auth";
import type { SystemHealth } from "../types/system";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://127.0.0.1:8741";

export class ApiError extends Error {
  status: number;

  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function requestJson<T>(
  path: string,
  options: RequestInit & { token?: string } = {},
): Promise<T> {
  const { token, headers, ...rest } = options;
  const mergedHeaders: Record<string, string> = {
    Accept: "application/json",
    ...(rest.body ? { "Content-Type": "application/json" } : {}),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    ...(headers as Record<string, string> | undefined),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...rest,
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
): Promise<AuditLogEntryRow[]> {
  return requestJson<AuditLogEntryRow[]>(
    `/api/v1/admin/audit-logs?limit=${limit}`,
    {
      method: "GET",
      token,
    },
  );
}
