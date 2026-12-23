import React, { useCallback, useEffect, useRef, useState } from "react";
import { LoginScreen } from "./components/auth/LoginScreen";
import { SessionLockScreen } from "./components/auth/SessionLockScreen";
import { UnauthorizedScreen } from "./components/auth/UnauthorizedScreen";
import { IOCommandCentre } from "./components/io/IOCommandCentre";
import { CaseManagementView } from "./components/cases/CaseManagementView";
import { CaseDetailView } from "./components/cases/CaseDetailView";
import { AssignEvidenceFolderView } from "./components/cases/AssignEvidenceFolderView";
import {
  CasePipelineBar,
  type PipelineStageKey,
} from "./components/cases/CasePipelineBar";
import { EvidenceWorkspaceView } from "./components/evidence/EvidenceWorkspaceView";
import {
  IntelligenceWorkspaceView,
  type IntelligenceTab,
} from "./components/intelligence/IntelligenceWorkspaceView";
import { AdminDashboard } from "./components/admin/AdminDashboard";
import { UserManagementView } from "./components/admin/UserManagementView";
import { AuditLogView } from "./components/admin/AuditLogView";
import {
  WorkstationShell,
  type AppRouteKey,
} from "./components/layout/WorkstationShell";
import { ReportsWorkspaceView } from "./components/reports/ReportsWorkspaceView";
import { BrandMark } from "./components/layout/BrandMark";
import { Button, Panel } from "./components/ui";
import {
  ApiError,
  fetchAdminDashboard,
  fetchCaseDetail,
  fetchIoCommandCentre,
  fetchSessionState,
  fetchSetupStatus,
  lockSessionApi,
  logoutApi,
  openSampleUpiFraudCaseApi,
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
import {
  COOKIE_SESSION_SENTINEL,
  isBrowserWebMode,
  isDesktopElectronMode,
} from "./lib/runtime";

const TOKEN_STORAGE_KEY = "cybersleuth_session_token";

const ROUTE_TO_PATH: Record<AppRouteKey, string> = {
  "io-command-centre": "/dashboard",
  "io-cases": "/cases",
  "io-create-case": "/cases/new",
  "io-case-detail": "/cases",
  "io-assign-folder": "/cases",
  "io-evidence": "/evidence",
  "io-ai-assistant": "/intelligence",
  "io-reports": "/reports",
  "admin-dashboard": "/admin",
  "admin-users": "/admin/users",
  "admin-audit": "/admin/audit",
  "admin-anonymisation": "/admin/anonymisation",
  "admin-models": "/admin/ai",
  "admin-config": "/admin/settings",
};

function pathToRoute(pathname: string): { route: AppRouteKey | null; caseId: string | null } {
  const clean = pathname.replace(/\/+$/, "") || "/";
  if (clean === "/" || clean === "/login") {
    return { route: null, caseId: null };
  }
  const caseMatch = /^\/cases\/([0-9a-fA-F-]{36})$/.exec(clean);
  if (caseMatch) {
    return { route: "io-case-detail", caseId: caseMatch[1] };
  }
  const match = (Object.entries(ROUTE_TO_PATH) as Array<[AppRouteKey, string]>).find(
    ([, p]) => p === clean,
  );
  return { route: match ? match[0] : null, caseId: null };
}

function syncBrowserPath(nextPath: string): void {
  if (
    typeof window === "undefined" ||
    window.location.protocol === "file:" ||
    isDesktopElectronMode()
  ) {
    return;
  }
  if (window.location.pathname !== nextPath) {
    window.history.pushState(null, "", nextPath);
  }
}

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
  const [backendChecking, setBackendChecking] = useState(true);

  const [token, setToken] = useState<string | null>(() =>
    isDesktopElectronMode()
      ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
      : null,
  );
  const [user, setUser] = useState<UserSummary | null>(null);
  const [session, setSession] = useState<SessionSummary | null>(null);
  const [activeRoute, setActiveRoute] = useState<AppRouteKey>("io-command-centre");
  const [unauthorizedAttempt, setUnauthorizedAttempt] = useState<string | null>(
    null,
  );

  // Milestone 3 Case Navigation Context
  const [selectedCaseId, setSelectedCaseId] = useState<string | null>(null);
  const [intelligenceTab, setIntelligenceTab] =
    useState<IntelligenceTab>("analysis");
  const [isLoadingSampleCase, setIsLoadingSampleCase] = useState(false);
  const [openCreateCaseModal, setOpenCreateCaseModal] = useState(false);
  const [folderCaseContext, setFolderCaseContext] = useState<{
    id: string;
    crimeNumber: string;
    existingFolderPath: string | null;
  } | null>(null);

  // Dashboard data states
  const [ioData, setIoData] = useState<IOCommandCentreData | null>(null);
  const [ioLoading, setIoLoading] = useState(false);
  const [ioError, setIoError] = useState<string | null>(null);

  const [adminData, setAdminData] = useState<AdminDashboardData | null>(null);
  const [adminLoading, setAdminLoading] = useState(false);
  const [adminError, setAdminError] = useState<string | null>(null);

  const inactivityTimerRef = useRef<number | null>(null);

  const loadSetup = useCallback(async () => {
    setBackendChecking(true);
    const isVitest = import.meta.env.MODE === "test";
    const maxAttempts = !isVitest && isBrowserWebMode() ? 4 : 1;
    const retryDelaysMs = [3000, 5000, 8000];
    for (let attempt = 0; attempt < maxAttempts; attempt++) {
      try {
        const status = await fetchSetupStatus();
        setSetupStatus(status);
        setBackendReachable(true);
        setBackendChecking(false);
        return;
      } catch {
        if (attempt < maxAttempts - 1) {
          await new Promise((r) => window.setTimeout(r, retryDelaysMs[attempt] ?? 5000));
        }
      }
    }
    setBackendReachable(false);
    setSetupStatus(null);
    setBackendChecking(false);
  }, []);

  useEffect(() => {
    if (import.meta.env.MODE === "test" || backendReachable || !isBrowserWebMode()) return;
    const id = window.setInterval(() => {
      void loadSetup();
    }, 10000);
    return () => window.clearInterval(id);
  }, [backendReachable, loadSetup]);

  const clearSessionState = useCallback(() => {
    if (isDesktopElectronMode()) {
      window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    }
    setToken(null);
    setUser(null);
    setSession(null);
    setIoData(null);
    setAdminData(null);
    setSelectedCaseId(null);
    setFolderCaseContext(null);
    setUnauthorizedAttempt(null);
    syncBrowserPath("/login");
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

  useEffect(() => {
    let active = true;
    const bootstrap = async () => {
      await loadSetup();
      const stored = isDesktopElectronMode()
        ? window.sessionStorage.getItem(TOKEN_STORAGE_KEY)
        : COOKIE_SESSION_SENTINEL;
      if (stored) {
        try {
          const restored = await fetchSessionState(stored);
          if (!active) return;
          setToken(stored);
          setUser(restored.user);
          setSession(restored.session);
          const requested = isBrowserWebMode()
            ? pathToRoute(window.location.pathname)
            : { route: null, caseId: null };
          if (requested.route) {
            if (isRoutePermitted(restored.user, requested.route)) {
              if (requested.caseId) {
                setSelectedCaseId(requested.caseId);
              }
              setActiveRoute(requested.route);
            } else {
              setUnauthorizedAttempt(requested.route);
              setActiveRoute(defaultRouteForRole(restored.user));
            }
          } else {
            const defRoute = defaultRouteForRole(restored.user);
            setActiveRoute(defRoute);
            syncBrowserPath(ROUTE_TO_PATH[defRoute]);
          }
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

  const initialHomeLoadedRef = useRef(false);

  useEffect(() => {
    if (!token || !user || !session || session.is_locked) {
      initialHomeLoadedRef.current = false;
      return;
    }
    const shouldFetch = !initialHomeLoadedRef.current;
    if (user.role === "investigating_officer" && (activeRoute === "io-command-centre" || shouldFetch)) {
      initialHomeLoadedRef.current = true;
      void loadIoHome(token);
    }
    if (user.role === "administrator" && (activeRoute === "admin-dashboard" || shouldFetch)) {
      initialHomeLoadedRef.current = true;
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
    const nextToken = isDesktopElectronMode()
      ? auth.access_token
      : COOKIE_SESSION_SENTINEL;
    if (isDesktopElectronMode()) {
      window.sessionStorage.setItem(TOKEN_STORAGE_KEY, auth.access_token);
    }
    setToken(nextToken);
    setUser(auth.user);
    setSession(auth.session);
    setSelectedCaseId(null);
    setFolderCaseContext(null);
    setIoData(null);
    setAdminData(null);
    setUnauthorizedAttempt(null);
    const defRoute = defaultRouteForRole(auth.user);
    setActiveRoute(defRoute);
    syncBrowserPath(ROUTE_TO_PATH[defRoute]);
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
        // Proceed with local cleanup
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
    if (route === "io-create-case") {
      setOpenCreateCaseModal(true);
      setActiveRoute("io-cases");
      syncBrowserPath(ROUTE_TO_PATH["io-cases"]);
      return;
    }
    setActiveRoute(route);
    syncBrowserPath(ROUTE_TO_PATH[route]);
  };

  useEffect(() => {
    if (typeof window === "undefined" || isDesktopElectronMode()) return;
    const onPopState = () => {
      if (!user) return;
      const parsed = pathToRoute(window.location.pathname);
      if (!parsed.route) return;
      if (!isRoutePermitted(user, parsed.route)) {
        setUnauthorizedAttempt(parsed.route);
        return;
      }
      setUnauthorizedAttempt(null);
      if (parsed.caseId) setSelectedCaseId(parsed.caseId);
      setActiveRoute(parsed.route);
    };
    window.addEventListener("popstate", onPopState);
    return () => window.removeEventListener("popstate", onPopState);
  }, [user]);

  const handleOpenCase = (caseId: string) => {
    setSelectedCaseId(caseId);
    setActiveRoute("io-case-detail");
    syncBrowserPath(`/cases/${caseId}`);
  };

  const handleOpenSampleUpiCase = async () => {
    if (!token) return;
    setIsLoadingSampleCase(true);
    setIoError(null);
    try {
      const sample = await openSampleUpiFraudCaseApi(token);
      await loadIoHome(token);
      handleOpenCase(sample.id);
    } catch (err) {
      handleApiFailure(err, setIoError);
    } finally {
      setIsLoadingSampleCase(false);
    }
  };

  const handlePipelineSelect = (stage: PipelineStageKey) => {
    if (stage === "case-detail") {
      if (selectedCaseId) {
        handleOpenCase(selectedCaseId);
      } else {
        handleNavigate("io-cases");
      }
      return;
    }
    if (stage === "evidence") {
      handleNavigate("io-evidence");
      return;
    }
    if (stage === "reports") {
      handleNavigate("io-reports");
      return;
    }
    setIntelligenceTab(stage);
    handleNavigate("io-ai-assistant");
  };

  const handleStartAssignFolder = async (caseId: string) => {
    if (!token) return;
    try {
      const detail = await fetchCaseDetail(token, caseId);
      setSelectedCaseId(caseId);
      setFolderCaseContext({
        id: detail.id,
        crimeNumber: detail.crime_number,
        existingFolderPath: detail.evidence_folder_path,
      });
      setActiveRoute("io-assign-folder");
    } catch (err) {
      handleApiFailure(err, setIoError);
    }
  };

  if (isInitializing) {
    return (
      <div className="min-h-screen bg-navy-950 text-slate-100 flex items-center justify-center p-6">
        <div className="text-center space-y-4">
          <div className="flex justify-center">
            <BrandMark />
          </div>
          <p className="text-xs font-mono text-slate-400">
            Verifying workstation session...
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
        backendChecking={backendChecking}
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
            handleNavigate(defaultRouteForRole(user));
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
            onOpenGraph={() => {
              if (ioData?.recent_cases?.[0]) {
                setSelectedCaseId(ioData.recent_cases[0].id);
              }
              setIntelligenceTab("graph");
              handleNavigate("io-ai-assistant");
            }}
            onOpenCase={handleOpenCase}
            onCreateNewCase={() => {
              setOpenCreateCaseModal(true);
              setActiveRoute("io-cases");
            }}
            onOpenSampleCase={() => void handleOpenSampleUpiCase()}
            isLoadingSampleCase={isLoadingSampleCase}
          />
        );
      case "io-cases":
      case "io-create-case":
        return (
          <CaseManagementView
            token={token}
            openCreateModalInitially={openCreateCaseModal}
            onConsumeCreateFlag={() => setOpenCreateCaseModal(false)}
            onSelectCase={handleOpenCase}
            onAssignFolder={(cid) => void handleStartAssignFolder(cid)}
            onOpenSampleCase={() => void handleOpenSampleUpiCase()}
            isLoadingSampleCase={isLoadingSampleCase}
          />
        );
      case "io-case-detail":
        return selectedCaseId ? (
          <>
            <CasePipelineBar
              activeStage="case-detail"
              onSelectStage={handlePipelineSelect}
            />
            <CaseDetailView
              token={token}
              caseId={selectedCaseId}
              onBackToCases={() => setActiveRoute("io-cases")}
              onAssignFolder={(cid) => void handleStartAssignFolder(cid)}
            />
          </>
        ) : (
          <CaseManagementView
            token={token}
            onSelectCase={handleOpenCase}
            onAssignFolder={(cid) => void handleStartAssignFolder(cid)}
            onOpenSampleCase={() => void handleOpenSampleUpiCase()}
            isLoadingSampleCase={isLoadingSampleCase}
          />
        );
      case "io-assign-folder":
        return folderCaseContext ? (
          <AssignEvidenceFolderView
            token={token}
            caseId={folderCaseContext.id}
            crimeNumber={folderCaseContext.crimeNumber}
            existingFolderPath={folderCaseContext.existingFolderPath}
            onAssigned={() => {
              setActiveRoute("io-case-detail");
            }}
            onCancel={() => {
              setActiveRoute(selectedCaseId ? "io-case-detail" : "io-cases");
            }}
          />
        ) : (
          <CaseManagementView
            token={token}
            onSelectCase={handleOpenCase}
            onAssignFolder={(cid) => void handleStartAssignFolder(cid)}
            onOpenSampleCase={() => void handleOpenSampleUpiCase()}
            isLoadingSampleCase={isLoadingSampleCase}
          />
        );
      case "io-evidence":
        return (
          <>
            {selectedCaseId && (
              <CasePipelineBar
                activeStage="evidence"
                onSelectStage={handlePipelineSelect}
              />
            )}
            <EvidenceWorkspaceView
              token={token}
              initialCaseId={selectedCaseId}
              onAssignFolder={(cid) => void handleStartAssignFolder(cid)}
              onOpenCases={() => handleNavigate("io-cases")}
            />
          </>
        );
      case "io-ai-assistant":
        return (
          <>
            {selectedCaseId && (
              <CasePipelineBar
                activeStage={intelligenceTab}
                onSelectStage={handlePipelineSelect}
              />
            )}
            <IntelligenceWorkspaceView
              token={token}
              initialCaseId={selectedCaseId}
              initialTab={intelligenceTab}
              onTabChange={setIntelligenceTab}
              onOpenEvidence={(cid) => {
                setSelectedCaseId(cid);
                handleNavigate("io-evidence");
              }}
              onOpenCases={() => handleNavigate("io-cases")}
            />
          </>
        );
      case "io-reports":
        return (
          <>
            {selectedCaseId && (
              <CasePipelineBar
                activeStage="reports"
                onSelectStage={handlePipelineSelect}
              />
            )}
            <ReportsWorkspaceView
              token={token}
              initialCaseId={selectedCaseId}
              onOpenCases={() => handleNavigate("io-cases")}
            />
          </>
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
          <div className="max-w-4xl space-y-5 cs-fade-in">
            <div>
              <p className="cs-eyebrow text-forensic-cyan">Governance Policy</p>
              <h1 className="text-2xl font-bold text-white mt-1">
                Data Isolation &amp; Case Access Controls
              </h1>
              <p className="text-xs text-slate-400 mt-1">
                CyberSleuth AI enforces strict officer-level case isolation and does not expose unredacted PII across officers.
              </p>
            </div>
            <Panel surface="graphite" title="Active Isolation Controls">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs text-slate-200">
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="font-mono text-[10px] uppercase text-forensic-cyan">Cross-Officer Isolation</p>
                  <p className="font-semibold mt-1 text-white">Enforced at database query layer</p>
                </div>
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="font-mono text-[10px] uppercase text-forensic-cyan">Audit Chain</p>
                  <p className="font-semibold mt-1 text-white">Append-only SHA-256 ledger</p>
                </div>
              </div>
            </Panel>
          </div>
        );
      case "admin-models":
        return (
          <div className="max-w-4xl space-y-5 cs-fade-in">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="cs-eyebrow text-forensic-cyan">AI Governance</p>
                <h1 className="text-2xl font-bold text-white mt-1">
                  Local AI Runtime &amp; Retrieval Status
                </h1>
              </div>
              <Button variant="secondary" size="sm" onClick={() => handleNavigate("admin-dashboard")}>
                Back to Admin Dashboard
              </Button>
            </div>
            <Panel surface="graphite" title="Configured Runtime Telemetry">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs text-slate-100">
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">Configured Model</p>
                  <p className="font-mono font-semibold mt-1 break-all text-forensic-cyan">
                    {adminData?.system_readiness.active_model_filename ?? "qwen2.5-7b-instruct-q4_k_m.gguf"}
                  </p>
                </div>
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">Runtime Status</p>
                  <p className="font-mono font-semibold mt-1 uppercase text-amber-300">
                    {adminData?.system_readiness.model_status ?? "not_installed"}
                  </p>
                </div>
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">Fallback Mode</p>
                  <p className="font-mono font-semibold mt-1 text-white">
                    Deterministic Retrieval (Zero Cloud API)
                  </p>
                </div>
              </div>
            </Panel>
          </div>
        );
      case "admin-config":
        return (
          <div className="max-w-4xl space-y-5 cs-fade-in">
            <div className="flex flex-wrap items-end justify-between gap-3">
              <div>
                <p className="cs-eyebrow text-forensic-cyan">System Telemetry</p>
                <h1 className="text-2xl font-bold text-white mt-1">
                  Workstation Health &amp; Security Policy
                </h1>
              </div>
              <Button variant="secondary" size="sm" onClick={() => handleNavigate("admin-dashboard")}>
                Back to Admin Dashboard
              </Button>
            </div>
            <Panel surface="graphite" title="Live Infrastructure Checks">
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 text-xs text-slate-100">
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">PostgreSQL Status</p>
                  <p className="font-mono font-semibold mt-1 uppercase text-emerald-400">
                    {adminData?.system_readiness.database_status ?? "checking"}
                  </p>
                </div>
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">Network Policy</p>
                  <p className="font-mono font-semibold mt-1 text-white">
                    {adminData?.system_readiness.offline_mode ? "Offline Enforced" : "Web HTTPS / Local"}
                  </p>
                </div>
                <div className="p-4 bg-navy-900/80 border border-slate-700/70 rounded-md">
                  <p className="cs-eyebrow text-slate-400">Inactivity Lock</p>
                  <p className="font-mono font-semibold mt-1 text-forensic-cyan">
                    {adminData?.system_readiness.inactivity_timeout_minutes ?? 30} minutes
                  </p>
                </div>
              </div>
            </Panel>
          </div>
        );
    }
  };

  const alertCount =
    (ioData?.pending_evidence_reviews_count ?? 0) +
    (ioData?.processing_warnings_count ?? 0) +
    (ioData?.pending_verifications_count ?? 0);

  return (
    <WorkstationShell
      user={user}
      activeRoute={activeRoute}
      activeIntelligenceTab={intelligenceTab}
      readiness={currentReadiness}
      alertCount={alertCount}
      onNavigate={handleNavigate}
      onOpenIntelligenceTab={(tab) => {
        if (!selectedCaseId && ioData?.recent_cases?.[0]) {
          setSelectedCaseId(ioData.recent_cases[0].id);
        }
        setIntelligenceTab(tab);
        handleNavigate("io-ai-assistant");
      }}
      onNewInvestigation={() => {
        setOpenCreateCaseModal(true);
        handleNavigate("io-cases");
      }}
      onGlobalSearch={() => {
        handleNavigate(user.role === "administrator" ? "admin-audit" : "io-cases");
      }}
      onLockSession={() => void handleLockSession()}
      onSignOut={() => void handleSignOut()}
    >
      {renderWorkstationContent()}
    </WorkstationShell>
  );
};

export default App;
