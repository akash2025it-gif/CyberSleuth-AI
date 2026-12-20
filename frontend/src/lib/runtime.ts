/**
 * Dual-mode runtime detection (Electron desktop vs hosted web browser).
 * Keeps environment checks centralized instead of scattering them across UI components.
 */

export type DeploymentRuntimeMode = "desktop" | "web";

export const COOKIE_SESSION_SENTINEL = "__cookie_session__";

export function isDesktopElectronMode(): boolean {
  if (typeof window !== "undefined" && Boolean(window.cybersleuth)) {
    return true;
  }
  return import.meta.env.VITE_DEPLOYMENT_MODE === "desktop";
}

export function isBrowserWebMode(): boolean {
  return !isDesktopElectronMode();
}

export function getRuntimeMode(): DeploymentRuntimeMode {
  return isDesktopElectronMode() ? "desktop" : "web";
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL?.trim();
  if (configured) {
    return configured.replace(/\/+$/, "");
  }
  if (isDesktopElectronMode()) {
    return "http://127.0.0.1:8741";
  }
  // In hosted browser mode without an explicit VITE_API_BASE_URL, use same-origin relative /api paths.
  return "";
}

export function getCsrfTokenFromCookie(cookieName = "cs_csrf"): string | null {
  if (typeof document === "undefined" || !document.cookie) {
    return null;
  }
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const [rawKey, ...rest] = part.trim().split("=");
    if (rawKey === cookieName) {
      return decodeURIComponent(rest.join("="));
    }
  }
  return null;
}
