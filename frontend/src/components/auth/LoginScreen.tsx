import React, { useEffect, useState } from "react";
import {
  Activity,
  ArrowRight,
  Bot,
  Check,
  Copy,
  Cpu,
  Database,
  Eye,
  EyeOff,
  Lock,
  LogIn,
  Network,
  Scale,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import policeCyberLoginImg from "../../assets/images/police-cyber-login.jpg";
import cybersleuthShieldImg from "../../assets/images/cybersleuth-shield.jpg";
import { AlertBanner, Button, Input } from "../ui";
import {
  ApiError,
  bootstrapInitialAdmin,
  enterJudgeDemoApi,
  fetchSystemHealth,
  loginWithCredentials,
} from "../../lib/api";
import type { AuthResponse, SetupStatus } from "../../types/auth";
import type { SystemHealth } from "../../types/system";
import { isBrowserWebMode } from "../../lib/runtime";

const REMEMBERED_USERNAME_KEY = "cybersleuth_remembered_username";

function readRememberedUsername(): string {
  if (isBrowserWebMode()) return "";
  try {
    if (
      typeof window !== "undefined" &&
      typeof window.localStorage?.getItem === "function"
    ) {
      return window.localStorage.getItem(REMEMBERED_USERNAME_KEY) || "";
    }
  } catch {
    // Ignore storage restriction errors in sandboxed/test contexts
  }
  return "";
}

function writeRememberedUsername(username: string | null): void {
  if (isBrowserWebMode()) return;
  try {
    if (
      typeof window === "undefined" ||
      typeof window.localStorage?.setItem !== "function"
    ) {
      return;
    }
    if (username) {
      window.localStorage.setItem(REMEMBERED_USERNAME_KEY, username);
    } else {
      window.localStorage.removeItem(REMEMBERED_USERNAME_KEY);
    }
  } catch {
    // Ignore storage restriction errors in sandboxed/test contexts
  }
}

const DEFAULT_DEMO_EMAIL = "judge@cybersleuth.ai";
const DEFAULT_DEMO_PASSWORD = "CyberSleuth@Demo2026";

interface LoginScreenProps {
  setupStatus: SetupStatus | null;
  backendReachable: boolean;
  backendChecking?: boolean;
  onAuthenticated: (auth: AuthResponse) => void;
  onBootstrapComplete: () => Promise<void>;
}

export const LoginScreen: React.FC<LoginScreenProps> = ({
  setupStatus,
  backendReachable,
  backendChecking = false,
  onAuthenticated,
  onBootstrapComplete,
}) => {
  const isBootstrapMode = Boolean(setupStatus?.requires_initial_setup);
  const preferOfficerDefault = isBrowserWebMode() && import.meta.env.MODE !== "test";

  const [authTab, setAuthTab] = useState<"officer" | "judge" | "bootstrap">(
    !preferOfficerDefault && isBootstrapMode ? "bootstrap" : "officer",
  );
  const [copiedField, setCopiedField] = useState<"email" | "password" | null>(null);

  useEffect(() => {
    if (!preferOfficerDefault && isBootstrapMode) {
      setAuthTab("bootstrap");
    } else if (!isBootstrapMode && authTab === "bootstrap") {
      setAuthTab("officer");
    }
  }, [isBootstrapMode, preferOfficerDefault]);
  const [username, setUsername] = useState(() => readRememberedUsername());
  const [rememberMe, setRememberMe] = useState(() =>
    Boolean(readRememberedUsername()),
  );
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [fullName, setFullName] = useState("");
  const [badgeNumber, setBadgeNumber] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [setupToken, setSetupToken] = useState("");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [infoMessage, setInfoMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [health, setHealth] = useState<SystemHealth | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    fetchSystemHealth(controller.signal)
      .then((res) => setHealth(res))
      .catch(() => setHealth(null));
    return () => controller.abort();
  }, [backendReachable]);

  const handleLoginSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);
    setInfoMessage(null);
    setSuccessMessage(null);

    if (!username.trim() || !password) {
      setErrorMessage(
        "Enter both username and password to unlock the workstation.",
      );
      return;
    }

    setIsSubmitting(true);
    try {
      const cleanUsername = username.trim();
      const auth = await loginWithCredentials({
        username: cleanUsername,
        password,
      });
      writeRememberedUsername(rememberMe ? cleanUsername : null);
      onAuthenticated(auth);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(
          isBrowserWebMode()
            ? "Unable to reach CyberSleuth AI backend service."
            : "Unable to reach local CyberSleuth AI backend service on 127.0.0.1:8741.",
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleJudgeDemo = async () => {
    setErrorMessage(null);
    setInfoMessage(null);
    setSuccessMessage(null);
    setIsSubmitting(true);
    try {
      const auth = await enterJudgeDemoApi();
      onAuthenticated(auth);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage("Unable to start Judge Demo session. Please try again.");
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleBootstrapSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);
    setInfoMessage(null);
    setSuccessMessage(null);

    if (!username.trim() || !fullName.trim() || !password) {
      setErrorMessage("Complete username, full name, and password.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage("Passwords do not match.");
      return;
    }

    if (isBrowserWebMode() && !setupToken.trim()) {
      setErrorMessage(
        "Enter the INITIAL_SETUP_TOKEN configured in your backend environment.",
      );
      return;
    }

    setIsSubmitting(true);
    try {
      await bootstrapInitialAdmin({
        username: username.trim(),
        full_name: fullName.trim(),
        password,
        badge_number: badgeNumber.trim() || undefined,
        setup_token: setupToken.trim() || undefined,
      });
      setSuccessMessage(
        "Initial Police Administrator account provisioned. Sign in with your new credentials.",
      );
      setPassword("");
      setConfirmPassword("");
      setSetupToken("");
      await onBootstrapComplete();
    } catch (err) {
      setErrorMessage(
        err instanceof Error
          ? err.message
          : "Failed to provision initial Administrator account.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  const dbStatus =
    health?.database_status ??
    setupStatus?.database_status ??
    (backendReachable ? "checking" : "unreachable");

  const localAiStatusLabel = !backendReachable
    ? "Local AI Standby"
    : health?.model_status === "available"
      ? "Local AI Ready"
      : "Case-Record Analysis Ready";

  const copyDemoValue = async (field: "email" | "password", val: string) => {
    try {
      await navigator.clipboard?.writeText(val);
      setCopiedField(field);
      window.setTimeout(() => setCopiedField(null), 1800);
    } catch {
      // Ignore clipboard permissions in headless/restricted contexts
    }
  };

  const applyDemoCredentials = () => {
    setUsername(DEFAULT_DEMO_EMAIL);
    setPassword(DEFAULT_DEMO_PASSWORD);
    setAuthTab("officer");
    setErrorMessage(null);
  };

  return (
    <div className="relative min-h-screen w-full overflow-x-hidden bg-navy-950 text-slate-100 flex flex-col">
      {/* Full-bleed Police Cybercrime Command Centre Photograph */}
      <div aria-hidden="true" className="fixed inset-0 z-0">
        <img
          src={policeCyberLoginImg}
          alt=""
          className="h-full w-full object-cover object-center opacity-75"
        />
        <div className="absolute inset-0 bg-gradient-to-r from-navy-950/95 via-navy-900/75 to-navy-950/92" />
        <div className="absolute inset-0 bg-gradient-to-t from-navy-950 via-transparent to-navy-950/60" />
      </div>

      {/* Main Content Grid */}
      <div className="relative z-10 flex-1 flex flex-col lg:flex-row items-center justify-between max-w-7xl w-full mx-auto px-6 sm:px-10 py-8 lg:py-12 gap-10">
        {/* Left Hero Narrative & Forensics Capabilities */}
        <section
          aria-label="CyberSleuth AI Forensic Workstation Overview"
          className="w-full lg:w-[54%] flex flex-col justify-between space-y-8 lg:min-h-[540px]"
        >
          {/* Top Brand Lockup */}
          <div className="flex items-center gap-4 cs-fade-in">
            <div className="h-14 w-14 rounded-xl overflow-hidden border border-forensic-cyan/50 shadow-cyanGlow bg-navy-900 shrink-0">
              <img
                src={cybersleuthShieldImg}
                alt="CyberSleuth AI Shield"
                className="h-full w-full object-cover"
              />
            </div>
            <div>
              <h2 className="text-2xl sm:text-3xl font-sans font-bold tracking-tight text-white">
                CyberSleuth{" "}
                <span className="text-forensic-cyan">AI</span>
              </h2>
              <p className="text-xs sm:text-sm text-slate-300 mt-0.5">
                AI-Powered Digital Forensics &amp; Cybercrime Investigation
              </p>
            </div>
          </div>

          {/* Main Headline */}
          <div className="space-y-4 max-w-xl cs-fade-in">
            <div className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-forensic-blue/15 border border-forensic-cyan/30 text-forensic-cyan text-[11px] font-mono uppercase tracking-widest">
              <span className="h-1.5 w-1.5 rounded-full bg-forensic-cyan animate-pulse" />
              Police Cyber Forensics Workstation
            </div>
            <h1 className="text-4xl sm:text-5xl font-sans font-extrabold tracking-tight text-white leading-[1.12]">
              Investigate. Analyse.{" "}
              <span className="text-forensic-cyan">Uncover.</span>
            </h1>
            <p className="text-base sm:text-lg text-slate-300 leading-relaxed max-w-lg">
              Building a safer digital India with intelligent forensics,
              verifiable chain-of-custody evidence, and entity link analysis.
            </p>
          </div>

          {/* Capability Strip */}
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
            {[
              {
                icon: <Activity className="h-4 w-4 text-forensic-cyan" />,
                label: "Smart Analysis",
              },
              {
                icon: <Network className="h-4 w-4 text-forensic-cyan" />,
                label: "Evidence Correlation",
              },
              {
                icon: <Bot className="h-4 w-4 text-forensic-cyan" />,
                label: "AI Copilot",
              },
              {
                icon: <ShieldCheck className="h-4 w-4 text-forensic-cyan" />,
                label: "Secure & Reliable",
              },
            ].map((item) => (
              <div
                key={item.label}
                className="flex items-center gap-2.5 px-3 py-2.5 rounded-lg bg-navy-800/75 border border-slate-700/60 backdrop-blur-md"
              >
                <span className="shrink-0">{item.icon}</span>
                <span className="text-xs font-medium text-slate-200 leading-tight">
                  {item.label}
                </span>
              </div>
            ))}
          </div>

          {/* Unit Badge */}
          <div className="hidden lg:flex items-center gap-4 text-xs text-slate-400 font-mono pt-2">
            <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-md bg-navy-900/80 border border-slate-700/70 text-amber-300">
              <Scale className="h-3.5 w-3.5 text-amber-400" />
              Police Cyber Forensics Unit
            </span>
            <span>CASE ISOLATION // RBAC ENFORCED</span>
          </div>
        </section>

        {/* Right Glassmorphic Authentication Panel */}
        <main className="w-full max-w-[420px] cs-fade-in">
          <div className="cs-glass-card rounded-xl p-6 sm:p-8 space-y-5">
            {/* Segmented Mode Tabs (Judge Demo & Officer Login always accessible even while initial Admin setup is pending) */}
            <div
              role="tablist"
              aria-label="Authentication Mode"
              className={`grid ${isBootstrapMode ? "grid-cols-3" : "grid-cols-2"} p-1 rounded-lg bg-navy-950/80 border border-slate-700/70 gap-1`}
            >
              <button
                type="button"
                role="tab"
                aria-selected={authTab === "officer"}
                onClick={() => setAuthTab("officer")}
                className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-md text-xs font-semibold transition-all ${
                  authTab === "officer"
                    ? "bg-forensic-blue text-white shadow-glow"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <UserIcon className="h-3.5 w-3.5" aria-hidden="true" />
                Officer Login
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={authTab === "judge"}
                onClick={() => setAuthTab("judge")}
                className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-md text-xs font-semibold transition-all ${
                  authTab === "judge"
                    ? "bg-amber-500/20 text-amber-300 border border-amber-500/40"
                    : "text-slate-400 hover:text-slate-200"
                }`}
              >
                <Scale className="h-3.5 w-3.5" aria-hidden="true" />
                Judge Demo
              </button>
              {isBootstrapMode && (
                <button
                  type="button"
                  role="tab"
                  aria-selected={authTab === "bootstrap"}
                  onClick={() => setAuthTab("bootstrap")}
                  className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-md text-xs font-semibold transition-all ${
                    authTab === "bootstrap"
                      ? "bg-forensic-cyan/20 text-forensic-cyan border border-forensic-cyan/40"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                  Admin Setup
                </button>
              )}
            </div>

            <div className="text-center space-y-1">
              <h1 className="text-2xl font-sans font-bold text-white tracking-tight">
                {authTab === "bootstrap"
                  ? "Initialize Admin"
                  : authTab === "judge"
                    ? "Judge Demo Sandbox"
                    : "Welcome Back"}
              </h1>
              <p className="text-xs text-slate-400">
                {authTab === "bootstrap"
                  ? "Provision the initial Police Administrator account"
                  : authTab === "judge"
                    ? "Launch an isolated Investigating Officer workspace with synthetic UPI fraud evidence"
                    : "Sign in to continue your investigation"}
              </p>
            </div>

            {backendChecking && isBrowserWebMode() ? (
              <AlertBanner
                tone="info"
                title="Connecting to Production API Service"
                message="Waking the CyberSleuth AI backend service (initial cold start may take 30–50 seconds). Retrying automatically..."
              />
            ) : (
              !backendReachable && (
                <AlertBanner
                  tone="critical"
                  title={
                    isBrowserWebMode()
                      ? "Production Backend Service Unreachable"
                      : "Local Backend Service Unreachable"
                  }
                  message={
                    isBrowserWebMode()
                      ? "Unable to reach the CyberSleuth AI API service. Check network connectivity or backend status."
                      : "Start the local CyberSleuth AI FastAPI service on 127.0.0.1:8741 before signing in."
                  }
                />
              )
            )}

            {errorMessage && (
              <AlertBanner
                tone="critical"
                title="Authentication Notice"
                message={errorMessage}
              />
            )}
            {infoMessage && (
              <AlertBanner
                tone="info"
                title="Account Recovery"
                message={infoMessage}
              />
            )}
            {successMessage && (
              <AlertBanner
                tone="success"
                title="Provisioning Complete"
                message={successMessage}
              />
            )}

            {authTab === "bootstrap" && isBootstrapMode ? (
              <div className="space-y-4">
                <form
                  onSubmit={(e) => void handleBootstrapSubmit(e)}
                  className="space-y-3"
                  noValidate
                >
                <Input
                  label="Admin Username"
                  placeholder="e.g., admin.cyber"
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  required
                />
                <Input
                  label="Full Name"
                  placeholder="e.g., Inspector Rajesh Kumar"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
                <Input
                  label="Badge / Service ID"
                  placeholder="e.g., IPS-CYB-001"
                  value={badgeNumber}
                  onChange={(e) => setBadgeNumber(e.target.value)}
                />
                {isBrowserWebMode() && (
                  <Input
                    label="Initial Setup Token"
                    type="password"
                    placeholder="Configured INITIAL_SETUP_TOKEN"
                    value={setupToken}
                    onChange={(e) => setSetupToken(e.target.value)}
                    required
                  />
                )}
                <Input
                  label="Password (min 10 characters)"
                  type="password"
                  placeholder="Minimum 10 characters"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  required
                />
                <Input
                  label="Confirm Password"
                  type="password"
                  placeholder="Re-enter password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  required
                />
                <Button
                  type="submit"
                  variant="primary"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  className="w-full"
                >
                  Provision Administrator
                </Button>
              </form>
              <Button
                type="button"
                variant="secondary"
                size="md"
                isLoading={isSubmitting}
                disabled={!backendReachable}
                onClick={() => void handleJudgeDemo()}
                leftIcon={<Scale className="h-4 w-4 text-amber-400" aria-hidden="true" />}
                className="w-full text-xs font-semibold border-amber-500/40 hover:border-amber-400/80 text-amber-200 bg-navy-900/70"
              >
                Enter Judge Demo (Synthetic IO Sandbox)
              </Button>
            </div>
            ) : authTab === "judge" ? (
              <div className="space-y-4">
                <div className="p-4 rounded-lg bg-navy-950/75 border border-amber-500/30 space-y-2 text-xs text-slate-300">
                  <p className="font-semibold text-amber-300 flex items-center gap-1.5">
                    <Scale className="h-3.5 w-3.5" />
                    Synthetic Evaluation Environment
                  </p>
                  <p className="leading-relaxed text-slate-400">
                    Explore the complete police cyber-forensics workflow—including
                    UPI fraud relationship graphs, SHA-256 evidence records,
                    investigation leads, timeline, AI Assistant, and reports—with
                    zero setup. Contains <strong className="text-amber-200">fully synthetic demonstration data only</strong>;
                    not connected to official police databases.
                  </p>
                </div>

                <div className="p-3 rounded-lg bg-navy-950/80 border border-slate-700/70 space-y-2 text-[11px]">
                  <div className="flex items-center justify-between">
                    <span className="font-mono uppercase tracking-wider text-forensic-cyan">
                      Synthetic Demo Credentials (IO)
                    </span>
                    <button
                      type="button"
                      onClick={applyDemoCredentials}
                      className="text-amber-300 hover:text-amber-200 font-semibold underline"
                    >
                      Fill Login Form
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-2 font-mono text-slate-200">
                    <span className="truncate">{DEFAULT_DEMO_EMAIL}</span>
                    <button
                      type="button"
                      aria-label="Copy demo email"
                      onClick={() => void copyDemoValue("email", DEFAULT_DEMO_EMAIL)}
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-navy-800 hover:bg-navy-700 text-slate-300"
                    >
                      {copiedField === "email" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      <span>{copiedField === "email" ? "Copied" : "Copy"}</span>
                    </button>
                  </div>
                  <div className="flex items-center justify-between gap-2 font-mono text-slate-200">
                    <span className="truncate">{DEFAULT_DEMO_PASSWORD}</span>
                    <button
                      type="button"
                      aria-label="Copy demo password"
                      onClick={() => void copyDemoValue("password", DEFAULT_DEMO_PASSWORD)}
                      className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-navy-800 hover:bg-navy-700 text-slate-300"
                    >
                      {copiedField === "password" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      <span>{copiedField === "password" ? "Copied" : "Copy"}</span>
                    </button>
                  </div>
                </div>

                <Button
                  type="button"
                  variant="primary"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  onClick={() => void handleJudgeDemo()}
                  leftIcon={<Scale className="h-4 w-4" aria-hidden="true" />}
                  className="w-full h-11 bg-amber-500 hover:bg-amber-400 text-navy-950 border-amber-400 font-bold"
                >
                  Enter Judge Demo (Synthetic IO Sandbox)
                </Button>
              </div>
            ) : (
              <>
                <form
                  onSubmit={(e) => void handleLoginSubmit(e)}
                  className="space-y-4"
                  noValidate
                >
                  <Input
                    label="Username"
                    hideLabel
                    leftIcon={<UserIcon className="h-4 w-4" />}
                    autoComplete="username"
                    placeholder="Username or Email"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />

                  <Input
                    label="Password"
                    hideLabel
                    leftIcon={<Lock className="h-4 w-4" />}
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    rightElement={
                      <button
                        type="button"
                        aria-label={
                          showPassword ? "Hide password" : "Show password"
                        }
                        onClick={() => setShowPassword((prev) => !prev)}
                        className="p-1 text-slate-400 hover:text-forensic-cyan rounded-sm transition-colors"
                      >
                        {showPassword ? (
                          <EyeOff className="h-4 w-4" aria-hidden="true" />
                        ) : (
                          <Eye className="h-4 w-4" aria-hidden="true" />
                        )}
                      </button>
                    }
                    required
                  />

                  <div className="flex items-center justify-between text-xs">
                    <label className="flex items-center gap-2 text-slate-300 cursor-pointer select-none">
                      <input
                        type="checkbox"
                        checked={rememberMe}
                        onChange={(e) => setRememberMe(e.target.checked)}
                        className="h-3.5 w-3.5 rounded border-slate-600 bg-navy-900 accent-forensic-blue"
                      />
                      Remember Me
                    </label>

                    <button
                      type="button"
                      onClick={() =>
                        setInfoMessage(
                          "Password resets are offline-only and require verification by your Police Administrator.",
                        )
                      }
                      className="font-medium text-forensic-cyan hover:underline"
                    >
                      Forgot Password?
                    </button>
                  </div>

                  <Button
                    type="submit"
                    variant="primary"
                    size="lg"
                    isLoading={isSubmitting}
                    disabled={!backendReachable}
                    leftIcon={<LogIn className="h-4 w-4" aria-hidden="true" />}
                    className="w-full h-11 text-sm font-semibold"
                  >
                    Sign In
                  </Button>
                </form>

                <div className="space-y-3 pt-1 text-center">
                  <div className="flex items-center gap-3 text-xs text-slate-500">
                    <span className="h-px flex-1 bg-slate-700/70" />
                    <span>or</span>
                    <span className="h-px flex-1 bg-slate-700/70" />
                  </div>

                  <div className="p-2.5 rounded-lg bg-navy-950/70 border border-slate-700/60 text-left space-y-1.5 text-[11px]">
                    <div className="flex items-center justify-between">
                      <span className="font-mono text-forensic-cyan uppercase tracking-wider">
                        Demo IO Account (Synthetic)
                      </span>
                      <button
                        type="button"
                        onClick={applyDemoCredentials}
                        className="text-amber-300 hover:text-amber-200 font-semibold underline"
                      >
                        Fill Demo
                      </button>
                    </div>
                    <div className="flex items-center justify-between gap-2 font-mono text-slate-300">
                      <span className="truncate">{DEFAULT_DEMO_EMAIL}</span>
                      <button
                        type="button"
                        aria-label="Copy demo email on officer login"
                        onClick={() => void copyDemoValue("email", DEFAULT_DEMO_EMAIL)}
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-navy-800 hover:bg-navy-700 text-slate-300 shrink-0"
                      >
                        {copiedField === "email" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      </button>
                    </div>
                    <div className="flex items-center justify-between gap-2 font-mono text-slate-300">
                      <span className="truncate">{DEFAULT_DEMO_PASSWORD}</span>
                      <button
                        type="button"
                        aria-label="Copy demo password on officer login"
                        onClick={() => void copyDemoValue("password", DEFAULT_DEMO_PASSWORD)}
                        className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-navy-800 hover:bg-navy-700 text-slate-300 shrink-0"
                      >
                        {copiedField === "password" ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                      </button>
                    </div>
                  </div>

                  <Button
                    type="button"
                    variant="secondary"
                    size="lg"
                    isLoading={isSubmitting}
                    disabled={!backendReachable}
                    onClick={() => void handleJudgeDemo()}
                    leftIcon={<Scale className="h-4 w-4 text-amber-400" aria-hidden="true" />}
                    rightIcon={<ArrowRight className="h-3.5 w-3.5 text-slate-400" aria-hidden="true" />}
                    className="w-full h-11 text-xs sm:text-sm font-semibold border-amber-500/40 hover:border-amber-400/80 text-amber-200 bg-navy-900/70"
                  >
                    Enter Judge Demo (Synthetic IO Sandbox)
                  </Button>
                </div>
              </>
            )}

            <p className="flex items-center justify-center gap-1.5 text-[11px] text-slate-400 pt-1 border-t border-slate-700/50">
              <ShieldCheck
                className="h-3.5 w-3.5 text-forensic-cyan"
                aria-hidden="true"
              />
              <span>Secure &bull; Trusted &bull; Forensic-Grade</span>
            </p>
          </div>
        </main>
      </div>

      {/* Bottom Workstation System Status Bar */}
      <footer className="relative z-20 h-9 bg-navy-950/90 backdrop-blur-md text-slate-300 border-t border-slate-800/80 px-6 flex items-center justify-between text-[11px] font-sans">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-2 w-2 rounded-full ${
                backendReachable
                  ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.75)]"
                  : "bg-red-500"
              }`}
            />
            <span className="text-slate-100 font-medium">
              {backendReachable ? "System Online" : "System Offline"}
            </span>
          </div>

          <span className="text-slate-700">|</span>

          <div className="flex items-center gap-1.5 text-slate-300">
            <Cpu className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />
            <span>{localAiStatusLabel}</span>
          </div>

          <span className="hidden sm:inline text-slate-700">|</span>

          <div className="hidden sm:flex items-center gap-1.5 text-slate-400 font-mono text-[10.5px]">
            <Database className="h-3 w-3 text-forensic-cyan" aria-hidden="true" />
            <span>DB: {dbStatus}</span>
          </div>
        </div>

        <div className="text-slate-500 font-mono text-[11px]">
          CyberSleuth AI Workstation
        </div>
      </footer>
    </div>
  );
};
