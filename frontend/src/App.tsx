import React, { useCallback, useEffect, useRef, useState } from "react";
import { LoginScreen } from "./components/auth/LoginScreen";
import { SessionLockScreen } from "./components/auth/SessionLockScreen";
import { UnauthorizedScreen } from "./components/auth/UnauthorizedScreen";
import { IOCommandCentre } from "./components/io/IOCommandCentre";
import { AdminDashboard } from "./components/admin/AdminDashboard";
import { UserManagementView } from "./components/admin/UserManagementView";
import { AuditLogView } from "./components/admin/AuditLogView";
import {
  WorkstationShell,
  type AppRouteKey,
} from "./components/layout/WorkstationShell";
import { ModuleReadinessView } from "./components/shared/ModuleReadinessView";
import { BrandMark } from "./components/layout/BrandMark";
import {
  ApiError,
  fetchAdminDashboard,
  fetchIoCommandCentre,
  fetchSessionState,
  fetchSetupStatus,
  lockSessionApi,
  logoutApi,
} from "./lib/api";
import type {
  AdminDashboardData,
  AuthResponse,
  IOCommandCentreData,
  SessionStateResponse,
  SessionSummary,
  SetupStatus,
  UserSummary,
} from "./types/auth";

const TOKEN_STORAGE_KEY = "cybersleuth_session_token";

function defaultRouteForRole(user: UserSummary): AppRouteKey {
  return user.role === "administrator"
    ? "admin-dashboard"
    : "io-command-centre";
}

function isRoutePermitted(user: UserSummary, route: AppRouteKey): boolean {
  if (user.role === "administrator") {
    return route.startsWith("admin-");
  }
  return route.startsWith("io-");
}

export const App: React.FC = () => {
  const [isInitializing, setIsInitializing] = useState(true);
  const [setupStatus, setSetupStatus] = useState<SetupStatus | null>(null);
  const [backendReachable, setBackendReachable] = useState(true);

  const [token, setToken] = useState<string | null>(() =>
    window.sessionStorage.getItem(TOKEN_STORAGE_KEY),
  );
  const [user, setUser] = useState<UserSummary | null>(null);
  const [session, setSession] = useState<SessionSummary | null>(null);
  const [activeRoute, setActiveRoute] = useState<AppRouteKey>("io-command-centre");
  const [unauthorizedAttempt, setUnauthorizedAttempt] = useState<string | null>(
    null,
  );

  // Dashboard data states
  const [ioData, setIoData] = useState<IOCommandCentreData | null>(null);
  const [ioLoading, setIoLoading] = useState(false);
  const [ioError, setIoError] = useState<string | null>(null);

  const [adminData, setAdminData] = useState<AdminDashboardData | null>(null);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const inactivityTimerRef = useRef<number | null>(null);

  const loadSetup = useCallback(async () => {
    try {
      const status = await fetchSetupStatus();
      setSetupStatus(status);
      setBackendReachable(true);
    } catch {
      setBackendReachable(false);
      setSetupStatus(null);
    }
  }, []);

  const clearSessionState = useCallback(() => {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    setToken(null);
    setUser(null);
    setSession(null);
    setIoData(null);
    setAdminData(null);
    setUnauthorizedAttempt(null);
  }, []);

  const handleApiFailure = useCallback(
    (err: unknown, setError: (msg: string) => void) => {
      if (err instanceof ApiError) {
        if (err.status === 423) {
          setSession((prev) => (prev ? { ...prev, is_locked: true } : prev));
          return;
        }
        if (err.status === 401) {
          clearSessionState();
          return;
        }
        setError(err.message);
        return;
      }
      setError(err instanceof Error ? err.message : "Unexpected backend error.");
    },
    [clearSessionState],
  );

  const loadIoHome = useCallback(
    async (authToken: string) => {
      setIoLoading(true);
      setIoError(null);
      try {
        const data = await fetchIoCommandCentre(authToken);
        setIoData(data);
      } catch (err) {
        handleApiFailure(err, setIoError);
      } finally {
        setIoLoading(false);
      }
    },
    [handleApiFailure],
  );

  const loadAdminHome = useCallback(
    async (authToken: string) => {
      setAdminLoading(true);
      setAdminError(null);
      try {
        const data = await fetchAdminDashboard(authToken);
        setAdminData(data);
      } catch (err) {
        handleApiFailure(err, setAdminError);
      } finally {
        setAdminLoading(false);
      }
    },
    [handleApiFailure],
  );

  // Restore session & probe setup status on initial mount
  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      await loadSetup();
      const stored = window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
      if (stored) {
        try {
          const restored = await fetchSessionState(stored);
          if (!active) return;
          setToken(stored);
          setUser(restored.user);
          setSession(restored.session);
          setActiveRoute(defaultRouteForRole(restored.user));
        } catch {
          if (!active) return;
          clearSessionState();
        }
      }
      if (active) {
        setIsInitializing(false);
      }
    };
    void bootstrap();
    return () => {
      active = false;
    };
  }, [clearSessionState, loadSetup]);

  // Fetch role-specific home data when authenticated and unlocked
  useEffect(() => {
    if (!token || !user || !session || session.is_locked) return;
    if (user.role === "investigating_officer" && activeRoute === "io-command-centre") {
      void loadIoHome(token);
    }
    if (user.role === "administrator" && activeRoute === "admin-dashboard") {
      void loadAdminHome(token);
    }
  }, [activeRoute, loadAdminHome, loadIoHome, session, token, user]);

  const handleLockSession = useCallback(async () => {
    if (!token) return;
    try {
      const locked = await lockSessionApi(token);
      setSession(locked.session);
    } catch {
      setSession((prev) => (prev ? { ...prev, is_locked: true } : prev));
    }
  }, [token]);

  // Configurable inactivity lock timer (30 minutes default from backend session policy)
  useEffect(() => {
    if (!token || !session || session.is_locked) {
      if (inactivityTimerRef.current !== null) {
        window.clearTimeout(inactivityTimerRef.current);
      }
      return;
    }

    const timeoutMs = Math.max(1, session.inactivity_timeout_minutes) * 60_000;

    const resetTimer = () => {
      if (inactivityTimerRef.current !== null) {
        window.clearTimeout(inactivityTimerRef.current);
      }
      inactivityTimerRef.current = window.setTimeout(() => {
        void handleLockSession();
      }, timeoutMs);
    };

    const events: Array<keyof WindowEventMap> = [
      "mousedown",
      "keydown",
      "scroll",
      "touchstart",
    ];
    events.forEach((evt) => window.addEventListener(evt, resetTimer, { passive: true }));
    resetTimer();

    return () => {
      if (inactivityTimerRef.current !== null) {
        window.clearTimeout(inactivityTimerRef.current);
      }
      events.forEach((evt) => window.removeEventListener(evt, resetTimer));
    };
  }, [handleLockSession, session, token]);

  const handleAuthenticated = (auth: AuthResponse) => {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, auth.access_token);
    setToken(auth.access_token);
    setUser(auth.user);
    setSession(auth.session);
    setUnauthorizedAttempt(null);
    setActiveRoute(defaultRouteForRole(auth.user));
  };

  const handleUnlocked = (state: SessionStateResponse) => {
    setUser(state.user);
    setSession(state.session);
  };

  const handleSignOut = async () => {
    if (token) {
      try {
        await logoutApi(token);
      } catch {
        // Proceed with local cleanup even if backend already expired the session.
      }
    }
    clearSessionState();
    await loadSetup();
  };

  const handleNavigate = (route: AppRouteKey) => {
    if (!user) return;
    if (!isRoutePermitted(user, route)) {
      setUnauthorizedAttempt(route);
      return;
    }
    setUnauthorizedAttempt(null);
    setActiveRoute(route);
  };

  if (isInitializing) {
    return (
      <div className="min-h-screen bg-obsidian text-ivory flex items-center justify-center p-6">
        <div className="text-center space-y-4">
          <BrandMark size={36} />
          <p className="text-xs font-mono text-stone">
            Verifying local workstation status...
          </p>
        </div>
      </div>
    );
  }

  if (!token || !user || !session) {
    return (
      <LoginScreen
        setupStatus={setupStatus}
        backendReachable={backendReachable}
        onAuthenticated={handleAuthenticated}
        onBootstrapComplete={loadSetup}
      />
    );
  }

  if (session.is_locked) {
    return (
      <SessionLockScreen
        user={user}
        token={token}
        inactivityMinutes={session.inactivity_timeout_minutes}
        onUnlocked={handleUnlocked}
        onSignOut={handleSignOut}
      />
    );
  }

  const currentReadiness =
    user.role === "administrator"
      ? (adminData?.system_readiness ?? null)
      : (ioData?.system_readiness ?? null);

  const renderWorkstationContent = () => {
    if (unauthorizedAttempt) {
      return (
        <UnauthorizedScreen
          currentRole={user.role}
          attemptedSection={unauthorizedAttempt}
          onReturnHome={() => {
            setUnauthorizedAttempt(null);
            setActiveRoute(defaultRouteForRole(user));
          }}
        />
      );
    }

    switch (activeRoute) {
      case "io-command-centre":
        return (
          <IOCommandCentre
            user={user}
            data={ioData}
            isLoading={ioLoading}
            error={ioError}
            onRefresh={() => void loadIoHome(token)}
            onNavigate={handleNavigate}
          />
        );
      case "io-cases":
      case "io-create-case":
        return (
          <ModuleReadinessView
            milestone="Milestone 3"
            title={
              activeRoute === "io-create-case"
                ? "Case Registration & Manual Folder Intake"
                : "My Investigation Cases"
            }
            description="Full case CRUD, status transitions, case reopen history, and native Electron manual folder assignment activate in Milestone 3."
            capabilities={[
              "Create isolated cybercrime cases with crime number, incident date, police station, and district.",
              "Manually select exactly one local evidence folder per case via native desktop dialog.",
              "Guarantee zero cross-case mixing of evidence records, chats, or analytical memory.",
            ]}
            returnLabel="Back to Command Centre"
            onReturn={() => handleNavigate("io-command-centre")}
          />
        );
      case "io-evidence":
        return (
          <ModuleReadinessView
            milestone="Milestones 4–5"
            title="Digital Evidence Processing & Intelligence Graph"
            description="SHA-256 verification, CDR/IPDR/CAF/Bank parsing, chronological timeline, and NetworkX entity graph activate in Milestones 4–5."
            capabilities={[
              "Compute SHA-256 on original read-only files before any parsing runs.",
              "Track every parsed record back to its exact source file and row/page number.",
              "Detect contact spikes, rapid credit-to-debit movements, and cross-record correlations.",
            ]}
            returnLabel="Back to Command Centre"
            onReturn={() => handleNavigate("io-command-centre")}
          />
        );
      case "io-ai-assistant":
        return (
          <ModuleReadinessView
            milestone="Milestone 6"
            title="Local Bilingual AI Investigation Assistant"
            description="Offline llama.cpp inference with Tamil, English, and mixed Tamil-English evidence-grounded Q&A activates in Milestone 6."
            capabilities={[
              "Retrieve case-isolated evidence snippets and deterministic database calculations.",
              "Cite exact case, file, and row/page sources and explicitly refuse when evidence is missing.",
              "Provide advisory legal guidance requiring Legal Cell verification.",
            ]}
            returnLabel="Back to Command Centre"
            onReturn={() => handleNavigate("io-command-centre")}
          />
        );
      case "io-reports":
        return (
          <ModuleReadinessView
            milestone="Milestone 7"
            title="Investigation Reports & Draft Generation"
            description="Bilingual PDF (ReportLab) and DOCX (python-docx) generation with mandatory field validation and SHA-256 provenance activates in Milestone 7."
            capabilities={[
              "Generate Investigation Reports, Case Summaries, Telecom/Bank Request Letters, and Email Drafts.",
              "Preview documents before export and store outputs strictly outside evidence folders.",
            ]}
            returnLabel="Back to Command Centre"
            onReturn={() => handleNavigate("io-command-centre")}
          />
        );
      case "admin-dashboard":
        return (
          <AdminDashboard
            user={user}
            data={adminData}
            isLoading={adminLoading}
            error={adminError}
            onRefresh={() => void loadAdminHome(token)}
            onNavigate={handleNavigate}
          />
        );
      case "admin-users":
        return <UserManagementView token={token} currentUser={user} />;
      case "admin-audit":
        return <AuditLogView token={token} />;
      case "admin-anonymisation":
        return (
          <ModuleReadinessView
            milestone="Milestone 7"
            title="Explicit & Auditable Data Anonymisation"
            description="Reviewable PII/telecom masking prior to authorized inter-unit sharing activates in Milestone 7."
            capabilities={[
              "Preview proposed redactions before exporting anonymised datasets.",
              "Record every anonymisation action in the append-only audit ledger.",
            ]}
            returnLabel="Back to Admin Dashboard"
            onReturn={() => handleNavigate("admin-dashboard")}
          />
        );
      case "admin-models":
        return (
          <ModuleReadinessView
            milestone="Milestones 6–7"
            title="Local AI Model & SHA-256 Governance"
            description={`Configured offline model: ${
              adminData?.system_readiness.active_model_filename ??
              "qwen2.5-7b-instruct-q4_k_m.gguf"
            } (${adminData?.system_readiness.model_status ?? "not_installed"}).`}
            capabilities={[
              "Verify SHA-256 checksums of local GGUF weights before enabling inference.",
              "Record model release, filename, and checksum in audit logs during AI operations.",
            ]}
            returnLabel="Back to Admin Dashboard"
            onReturn={() => handleNavigate("admin-dashboard")}
          />
        );
      case "admin-config":
        return (
          <ModuleReadinessView
            milestone="Milestone 7"
            title="Workstation System Health & Configuration"
            description={`PostgreSQL status: ${
              adminData?.system_readiness.database_status ?? "checking"
            } • Offline enforcement: ${
              adminData?.system_readiness.offline_mode ? "Enabled" : "Local"
            } • Inactivity Lock: ${
              adminData?.system_readiness.inactivity_timeout_minutes ?? 30
            } minutes.`}
            capabilities={[
              "Configure session inactivity lock timeout and security thresholds.",
              "Monitor local database reachability and storage boundaries without cloud dependencies.",
            ]}
            returnLabel="Back to Admin Dashboard"
            onReturn={() => handleNavigate("admin-dashboard")}
          />
        );
    }
  };

  return (
    <WorkstationShell
      user={user}
      activeRoute={activeRoute}
      readiness={currentReadiness}
      onNavigate={handleNavigate}
      onLockSession={() => void handleLockSession()}
      onSignOut={() => void handleSignOut()}
    >
      {renderWorkstationContent()}
    </WorkstationShell>
  );
};

export default App;
