import React, { useEffect, useState } from "react";
import {
  Cpu,
  Database,
  Eye,
  EyeOff,
  Lock,
  User as UserIcon,
  WifiOff,
} from "lucide-react";
import investigationSceneImg from "../../assets/images/left-investigation-scene.jpg";
import goldJusticeShieldImg from "../../assets/images/gold-justice-shield.png";
import courthouseBackdropImg from "../../assets/images/courthouse-backdrop.jpg";
import { AlertBanner, Button, Input } from "../ui";
import {
  ApiError,
  bootstrapInitialAdmin,
  fetchSystemHealth,
  loginWithCredentials,
} from "../../lib/api";
import type { AuthResponse, SetupStatus } from "../../types/auth";
import type { SystemHealth } from "../../types/system";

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

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  const [fullName, setFullName] = useState("");
  const [badgeNumber, setBadgeNumber] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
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
    setSuccessMessage(null);

    if (!username.trim() || !password) {
      setErrorMessage(
        "Enter both username and password to unlock the workstation.",
      );
      return;
    }

    setIsSubmitting(true);
    try {
      const auth = await loginWithCredentials({
        username: username.trim(),
        password,
      });
      onAuthenticated(auth);
    } catch (err) {
      if (err instanceof ApiError) {
        setErrorMessage(err.message);
      } else {
        setErrorMessage(
          "Unable to reach local CyberSleuth AI backend service on 127.0.0.1:8741.",
        );
      }
    } finally {
      setIsSubmitting(false);
    }
  };

  const handleBootstrapSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);

    if (!username.trim() || !fullName.trim() || !password) {
      setErrorMessage("Complete username, full name, and password.");
      return;
    }
    if (password !== confirmPassword) {
      setErrorMessage("Passwords do not match.");
      return;
    }

    setIsSubmitting(true);
    try {
      await bootstrapInitialAdmin({
        username: username.trim(),
        full_name: fullName.trim(),
        password,
        badge_number: badgeNumber.trim() || undefined,
      });
      setSuccessMessage(
        "Initial Police Administrator account provisioned. Sign in with your new credentials.",
      );
      setPassword("");
      setConfirmPassword("");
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

  const localAiStatusLabel = backendReachable
    ? "Local AI Ready"
    : "Local AI Standby";
  const modelWeightsLabel =
    health?.model_status === "available" ? "Weights: Loaded" : "Weights: Pending";

  return (
    <div className="relative h-screen w-full overflow-hidden bg-ivory text-obsidian flex flex-col">
      {/* Main Diagonal Split Canvas */}
      <div className="relative flex-1 min-h-0 flex">
        {/* Right Warm Ivory Panel with Subtle Courthouse Architectural Backdrop */}
        <div
          aria-hidden="true"
          className="absolute inset-y-0 right-0 w-full lg:w-[66%] bg-ivory overflow-hidden"
        >
          <img
            src={courthouseBackdropImg}
            alt=""
            className="h-full w-full object-cover object-right opacity-75 select-none pointer-events-none"
          />
          <div
            className="absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 52% 48%, rgba(245, 241, 232, 0.90) 0%, rgba(245, 241, 232, 0.52) 68%, rgba(245, 241, 232, 0.25) 100%)",
            }}
          />
        </div>

        {/* Left Cinematic Forensic Photograph Panel with Diagonal Split */}
        <aside
          aria-label="CyberSleuth AI Forensic Backdrop"
          className="hidden lg:block relative w-[49%] h-full shrink-0 z-10 overflow-hidden bg-obsidian"
          style={{
            clipPath: "polygon(0 0, 100% 0, 88% 100%, 0 100%)",
          }}
        >
          <img
            src={investigationSceneImg}
            alt="Forensic investigation desk with magnifying glass over fingerprint, caution tape, and evidence photographs"
            className="h-full w-full object-cover object-bottom select-none"
          />

          {/* Moody vignette concentrated on top-center behind logo so foreground fingerprint & caution tape stay sharp */}
          <div
            aria-hidden="true"
            className="absolute inset-0 pointer-events-none"
            style={{
              background:
                "linear-gradient(180deg, rgba(23,23,23,0.92) 0%, rgba(23,23,23,0.68) 42%, rgba(23,23,23,0.16) 76%, rgba(23,23,23,0.45) 100%)",
            }}
          />

          {/* Centered Upper-Middle Gold Justice Shield & Brand Lockup */}
          <div className="absolute top-[11%] left-0 right-[10%] flex flex-col items-center text-center px-8 space-y-3">
            <img
              src={goldJusticeShieldImg}
              alt="CyberSleuth AI Gold Justice Shield"
              className="h-24 w-auto object-contain drop-shadow-[0_6px_18px_rgba(0,0,0,0.8)]"
            />
            <div className="space-y-1.5">
              <h2 className="text-4xl font-serif font-semibold tracking-tight text-ivory drop-shadow-sm">
                CyberSleuth AI
              </h2>
              <p className="text-sm text-ivory/85 tracking-wide">
                Digital Forensics &amp; Investigation
              </p>
              <p className="text-xs font-medium text-champagne tracking-[0.12em] pt-1">
                Investigate &bull; Analyse &bull; Solve
              </p>
            </div>
          </div>
        </aside>

        {/* Champagne Hairline Diagonal Seam Overlay */}
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="hidden lg:block pointer-events-none absolute inset-y-0 left-0 w-[49%] h-full z-20"
        >
          <line
            x1="100"
            y1="0"
            x2="88"
            y2="100"
            stroke="#B99A65"
            strokeWidth="0.4"
          />
        </svg>

        {/* Right Warm Ivory Authentication Area */}
        <main className="relative z-20 flex-1 flex items-center justify-center px-6 py-8 lg:pl-0 lg:pr-10">
          <div className="w-full max-w-[390px] space-y-5">
            {/* Editorial Serif Heading */}
            <div className="text-center space-y-1.5">
              <h1 className="text-[34px] leading-tight font-serif font-semibold text-obsidian tracking-tight">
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
                message="Start the FastAPI backend on 127.0.0.1:8741 before signing in."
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
                  required
                />
                <Input
                  label="Full Name"
                  hideLabel
                  surface="ivory"
                  placeholder="Full Name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  required
                />
                <Input
                  label="Badge ID"
                  hideLabel
                  surface="ivory"
                  placeholder="Service / Badge ID (Optional)"
                  value={badgeNumber}
                  onChange={(e) => setBadgeNumber(e.target.value)}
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
                  required
                />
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
                  className="w-full h-11 shadow-sm"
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
                    className="pr-10"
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

                <div className="flex items-center justify-between text-xs text-obsidian/70 pt-0.5">
                  <span className="font-mono text-[11px]">
                    30m inactivity lock
                  </span>
                  <span className="text-crimson font-medium">
                    Authorized Access Only
                  </span>
                </div>

                <Button
                  type="submit"
                  variant="danger"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  className="w-full h-11 text-sm font-semibold tracking-wide shadow-sm"
                >
                  Sign In
                </Button>
              </form>
            )}

            <div className="space-y-2 pt-1 text-center">
              <div className="flex items-center gap-3 text-[11px] text-obsidian/45">
                <span className="h-px flex-1 bg-stone/45" />
                <span>or</span>
                <span className="h-px flex-1 bg-stone/45" />
              </div>
              <p className="text-[11px] text-obsidian/70 tracking-wide">
                Secure. Trusted. For a Safer Tomorrow.
              </p>
            </div>
          </div>
        </main>
      </div>

      {/* Bottom Workstation System Status Bar */}
      <footer className="relative z-30 h-10 bg-obsidian text-ivory border-t border-champagne/35 px-6 flex items-center justify-between text-[11px] font-mono">
        <div className="flex items-center gap-5">
          <div className="flex items-center gap-2">
            <span
              aria-hidden="true"
              className={`h-2 w-2 rounded-full ${
                backendReachable ? "bg-champagne" : "bg-crimson"
              }`}
            />
            <span className="text-ivory">
              {backendReachable ? "System Online" : "System Offline"}
            </span>
          </div>

          <div className="flex items-center gap-2 text-stone">
            <Cpu className="h-3.5 w-3.5 text-champagne" aria-hidden="true" />
            <span className="text-ivory">{localAiStatusLabel}</span>
            <span className="hidden lg:inline text-stone/80">
              ({modelWeightsLabel})
            </span>
          </div>

          <div className="hidden sm:flex items-center gap-2 text-stone">
            <Database className="h-3.5 w-3.5 text-champagne" aria-hidden="true" />
            <span>DB: {dbStatus}</span>
          </div>
        </div>

        <div className="flex items-center gap-4 text-stone">
          <span className="hidden md:inline-flex items-center gap-1.5">
            <WifiOff className="h-3 w-3 text-champagne" aria-hidden="true" />
            Offline Localhost (127.0.0.1)
          </span>
          <span className="text-champagne">CyberSleuth AI v0.1</span>
        </div>
      </footer>
    </div>
  );
};
