import React, { useEffect, useState } from "react";
import {
  Cpu,
  Database,
  Eye,
  EyeOff,
  Lock,
  LogIn,
  ShieldCheck,
  User as UserIcon,
} from "lucide-react";
import investigationSceneImg from "../../assets/images/left-investigation-scene.jpg";
import goldJusticeShieldImg from "../../assets/images/gold-justice-shield.png";
import courthouseBackdropImg from "../../assets/images/courthouse-backdrop.jpg";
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
    if (typeof window !== "undefined" && typeof window.localStorage?.getItem === "function") {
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
    if (typeof window === "undefined" || typeof window.localStorage?.setItem !== "function") {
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

interface LoginScreenProps {
  setupStatus: SetupStatus | null;
  backendReachable: boolean;
  onAuthenticated: (auth: AuthResponse) => void;
  onBootstrapComplete: () => Promise<void>;
}

export const LoginScreen: React.FC<LoginScreenProps> = ({
  setupStatus,
  backendReachable,
  onAuthenticated,
  onBootstrapComplete,
}) => {
  const isBootstrapMode = Boolean(setupStatus?.requires_initial_setup);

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
      : "Local AI Ready (Offline)";

  return (
    <div className="relative h-screen w-full overflow-hidden bg-ivory text-obsidian flex flex-col">
      {/* Main Diagonal Split Canvas */}
      <div className="relative flex-1 min-h-0 flex">
        {/* Right Warm Ivory Panel with Subtle Courthouse Columns Backdrop */}
        <div
          aria-hidden="true"
          className="absolute inset-y-0 right-0 w-full lg:w-[58%] bg-ivory overflow-hidden"
        >
          <img
            src={courthouseBackdropImg}
            alt=""
            className="h-full w-full object-cover object-right opacity-95 select-none pointer-events-none"
          />
          <div
            className="absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 46% 48%, rgba(245, 241, 232, 0.84) 0%, rgba(245, 241, 232, 0.38) 65%, rgba(245, 241, 232, 0.12) 100%)",
            }}
          />
        </div>

        {/* Diagonal Burgundy Ribbon & Soft Depth Shadow Seam matching exact reference */}
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="hidden lg:block pointer-events-none absolute inset-y-0 left-0 w-[63%] h-full z-10 drop-shadow-[10px_0_18px_rgba(23,23,23,0.22)]"
        >
          <polygon points="94.5,0 97.4,0 75.4,100 72.5,100" fill="#4B1919" />
          <polygon points="97.4,0 99.6,0 77.6,100 75.4,100" fill="#ECE2CE" />
        </svg>

        {/* Left Full Photographic Investigation Panel with Diagonal Cut */}
        <aside
          aria-label="CyberSleuth AI Forensic Backdrop"
          className="hidden lg:block relative w-[60%] h-full shrink-0 z-10 overflow-hidden bg-obsidian"
          style={{
            clipPath: "polygon(0 0, 99.2% 0, 76.2% 100%, 0 100%)",
          }}
        >
          <img
            src={investigationSceneImg}
            alt="Forensic investigation desk with Lady Justice statue, police caution tape, evidence photographs, and magnifying glass over latent fingerprint"
            className="h-full w-full object-cover object-center select-none"
          />

          {/* Moody vignette focusing upper-center dark space for crisp branding while keeping foreground fingerprint sharp */}
          <div
            aria-hidden="true"
            className="absolute inset-0 pointer-events-none"
            style={{
              background:
                "radial-gradient(ellipse at 45% 28%, rgba(16,16,16,0.78) 0%, rgba(16,16,16,0.38) 52%, rgba(16,16,16,0.22) 100%)",
            }}
          />

          {/* Centered Gold Justice Shield & Brand Wordmark */}
          <div className="absolute top-[11%] left-[6%] right-[18%] flex flex-col items-center text-center space-y-3">
            <img
              src={goldJusticeShieldImg}
              alt="CyberSleuth AI Gold Justice Shield"
              className="h-24 w-auto object-contain drop-shadow-[0_6px_18px_rgba(0,0,0,0.85)]"
            />
            <div className="space-y-1.5">
              <h2 className="text-[40px] leading-none font-sans font-bold tracking-tight text-white drop-shadow-[0_2px_10px_rgba(0,0,0,0.75)]">
                CyberSleuth{" "}
                <span className="text-champagne">AI</span>
              </h2>
              <p className="text-sm text-ivory/90 tracking-wide">
                AI-Assisted Cybercrime Investigation
              </p>
              <div className="flex items-center justify-center gap-3 pt-1.5">
                <span className="h-px w-10 bg-champagne/65" />
                <p className="text-xs font-medium text-champagne tracking-[0.12em]">
                  Investigate &bull; Analyse &bull; Solve
                </p>
                <span className="h-px w-10 bg-champagne/65" />
              </div>
            </div>
          </div>
        </aside>

        {/* Right Warm Ivory Login Area */}
        <main className="relative z-20 flex-1 flex items-center justify-center px-6 py-8 lg:-ml-10 lg:pr-14">
          <div className="w-full max-w-[360px] space-y-5">
            <div className="text-center space-y-1.5">
              <h1 className="text-[32px] leading-tight font-sans font-bold text-obsidian tracking-tight">
                {isBootstrapMode ? "Initialize Admin" : "Welcome Back"}
              </h1>
              <p className="text-sm text-obsidian/70">
                {isBootstrapMode
                  ? "Provision the initial Police Administrator account"
                  : "Sign in to continue your investigation"}
              </p>
            </div>

            {!backendReachable && (
              <AlertBanner
                tone="critical"
                title="Local Backend Service Unreachable"
                message={
                  isBrowserWebMode()
                    ? "Unable to connect to the CyberSleuth AI API server. Verify server availability before signing in."
                    : "Start the FastAPI backend on 127.0.0.1:8741 before signing in."
                }
              />
            )}

            {backendReachable &&
              setupStatus?.database_status !== "connected" && (
                <AlertBanner
                  tone="critical"
                  title="Local Database Unavailable"
                  message={`Database status is '${setupStatus?.database_status}'. Configure PostgreSQL in .env and apply migrations.`}
                />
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
                title="Credential Assistance"
                message={infoMessage}
              />
            )}

            {successMessage && (
              <AlertBanner
                tone="success"
                title="Administrator Provisioned"
                message={successMessage}
              />
            )}

            {isBootstrapMode ? (
              <form
                onSubmit={handleBootstrapSubmit}
                className="space-y-3"
                noValidate
              >
                <Input
                  label="Administrator Username"
                  hideLabel
                  surface="ivory"
                  leftIcon={<UserIcon className="h-4 w-4" />}
                  autoComplete="username"
                  placeholder="Administrator Username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="rounded-md"
                  required
                />
                <Input
                  label="Full Name"
                  hideLabel
                  surface="ivory"
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="rounded-md"
                  required
                />
                <Input
                  label="Badge ID"
                  hideLabel
                  surface="ivory"
                  placeholder="Service / Badge ID (Optional)"
                  value={badgeNumber}
                  onChange={(e) => setBadgeNumber(e.target.value)}
                  className="rounded-md"
                />
                <Input
                  label="Password"
                  hideLabel
                  surface="ivory"
                  leftIcon={<Lock className="h-4 w-4" />}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder="Password (min 10 chars, upper/lower/digit)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="rounded-md"
                  required
                />
                <Input
                  label="Confirm Password"
                  hideLabel
                  surface="ivory"
                  leftIcon={<Lock className="h-4 w-4" />}
                  type={showPassword ? "text" : "password"}
                  autoComplete="new-password"
                  placeholder="Confirm Password"
                  value={confirmPassword}
                  onChange={(e) => setConfirmPassword(e.target.value)}
                  className="rounded-md"
                  required
                />
                {isBrowserWebMode() && (
                  <Input
                    label="Initial Setup Token"
                    hideLabel
                    surface="ivory"
                    leftIcon={<ShieldCheck className="h-4 w-4" />}
                    type="password"
                    autoComplete="off"
                    placeholder="Initial Setup Token (from Render Env)"
                    value={setupToken}
                    onChange={(e) => setSetupToken(e.target.value)}
                    className="rounded-md"
                    required
                  />
                )}
                <label className="flex items-center gap-2 text-xs text-obsidian/75 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={showPassword}
                    onChange={(e) => setShowPassword(e.target.checked)}
                    className="accent-crimson"
                  />
                  Show password characters
                </label>
                <Button
                  type="submit"
                  variant="danger"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  className="w-full h-11 rounded-md shadow-sm bg-[#672323] hover:bg-[#531B1B]"
                >
                  Provision Administrator
                </Button>
              </form>
            ) : (
              <form
                onSubmit={handleLoginSubmit}
                className="space-y-3.5"
                noValidate
              >
                <Input
                  label="Username"
                  hideLabel
                  surface="ivory"
                  leftIcon={<UserIcon className="h-4 w-4" />}
                  autoComplete="username"
                  placeholder="Username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="rounded-md shadow-sm"
                  required
                />

                <div className="relative">
                  <Input
                    label="Password"
                    hideLabel
                    surface="ivory"
                    leftIcon={<Lock className="h-4 w-4" />}
                    type={showPassword ? "text" : "password"}
                    autoComplete="current-password"
                    placeholder="Password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="pr-10 rounded-md shadow-sm"
                    required
                  />
                  <button
                    type="button"
                    aria-label={
                      showPassword ? "Hide password" : "Show password"
                    }
                    onClick={() => setShowPassword((prev) => !prev)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 p-1.5 text-obsidian/55 hover:text-obsidian rounded-sm"
                  >
                    {showPassword ? (
                      <EyeOff className="h-4 w-4" aria-hidden="true" />
                    ) : (
                      <Eye className="h-4 w-4" aria-hidden="true" />
                    )}
                  </button>
                </div>

                <div className="flex items-center justify-between text-xs pt-0.5">
                  <label className="flex items-center gap-2 text-obsidian/80 cursor-pointer select-none font-medium">
                    <input
                      type="checkbox"
                      checked={rememberMe}
                      onChange={(e) => setRememberMe(e.target.checked)}
                      className="h-3.5 w-3.5 rounded-sm border-stone/60 accent-[#672323]"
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
                    className="font-medium text-[#702525] hover:underline"
                  >
                    Forgot Password?
                  </button>
                </div>

                <Button
                  type="submit"
                  variant="danger"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  leftIcon={<LogIn className="h-4 w-4" aria-hidden="true" />}
                  className="w-full h-11 rounded-md text-sm font-semibold tracking-wide shadow-sm bg-[#672323] hover:bg-[#531B1B] border-[#672323]"
                >
                  Sign In
                </Button>
              </form>
            )}

            <div className="space-y-3 pt-1 text-center">
              <div className="flex items-center gap-3 text-xs text-obsidian/55">
                <span className="h-px flex-1 bg-stone/40" />
                <span>or</span>
                <span className="h-px flex-1 bg-stone/40" />
              </div>

              <Button
                type="button"
                variant="ivory"
                size="lg"
                isLoading={isSubmitting}
                disabled={!backendReachable}
                onClick={() => void handleJudgeDemo()}
                className="w-full h-11 rounded-md text-sm font-semibold border-champagne/80 text-obsidian hover:bg-white shadow-sm"
              >
                Enter Judge Demo (Synthetic IO Sandbox)
              </Button>
              <p className="text-[11px] text-obsidian/65 leading-snug">
                Instant isolated Investigating Officer session with synthetic UPI fraud evidence. No Admin access or setup token required.
              </p>

              <p className="inline-flex items-center justify-center gap-1.5 text-xs text-obsidian/75 pt-1">
                <ShieldCheck className="h-4 w-4 text-obsidian/65" aria-hidden="true" />
                <span>Secure. Trusted. For a Safer Tomorrow.</span>
              </p>
            </div>
          </div>
        </main>
      </div>

      {/* Bottom Workstation System Status Bar */}
      <footer className="relative z-30 h-9 bg-[#121212] text-ivory border-t border-stone/20 px-6 flex items-center justify-between text-[11px] font-sans">
        <div className="flex items-center gap-3">
          <div className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-2 w-2 rounded-full ${
                backendReachable ? "bg-[#4BA86B]" : "bg-crimson"
              }`}
            />
            <span className="text-ivory font-medium">
              {backendReachable ? "System Online" : "System Offline"}
            </span>
          </div>

          <span className="text-stone/40">|</span>

          <div className="flex items-center gap-1.5 text-ivory/90">
            <Cpu className="h-3.5 w-3.5 text-champagne" aria-hidden="true" />
            <span>{localAiStatusLabel}</span>
          </div>

          <span className="hidden sm:inline text-stone/40">|</span>

          <div className="hidden sm:flex items-center gap-1.5 text-stone font-mono text-[10.5px]">
            <Database className="h-3 w-3 text-champagne" aria-hidden="true" />
            <span>DB: {dbStatus}</span>
          </div>
        </div>

        <div className="text-stone font-mono text-[11px]">
          CyberSleuth AI v1.0.0
        </div>
      </footer>
    </div>
  );
};
