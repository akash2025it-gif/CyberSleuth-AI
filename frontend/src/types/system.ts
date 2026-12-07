export interface SystemHealth {
  service: string;
  version: string;
  status: "ok" | "degraded";
  offline_mode: boolean;
  database_status: "connected" | "not_configured" | "unreachable";
  model_status: "available" | "not_installed";
  active_model_filename: string;
  timestamp_utc: string;
}
