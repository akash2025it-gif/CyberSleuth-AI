import React, { useEffect, useState } from "react";
import {
  Cpu,
  Database,
  Eye,
  EyeOff,
  Lock,
  ShieldCheck,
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
    health?.model_status === "available" ? "Weights: Loaded" : "Weights: Not Loaded";

  return (
    <div className="relative h-screen w-full overflow-hidden bg-ivory text-obsidian flex flex-col">
      {/* Main Diagonal Split Canvas */}
      <div className="relative flex-1 min-h-0 flex">
        {/* Right Warm Ivory Panel with Subtle Courthouse Architectural Backdrop */}
        <div
          aria-hidden="true"
          className="absolute inset-y-0 right-0 w-full lg:w-[62%] bg-ivory overflow-hidden"
        >
          <img
            src={courthouseBackdropImg}
            alt=""
            className="h-full w-full object-cover object-center opacity-70 select-none pointer-events-none"
          />
          {/* Soft ivory radial wash to guarantee crisp form contrast */}
          <div
            className="absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 64% 48%, rgba(245, 241, 232, 0.88) 0%, rgba(245, 241, 232, 0.48) 65%, rgba(245, 241, 232, 0.25) 100%)",
            }}
          />
        </div>

        {/* Left Cinematic Forensic Photograph Panel with Diagonal Split */}
        <aside
          aria-label="Forensic Investigation Scene"
          className="hidden lg:block relative w-[57%] h-full shrink-0 z-10 overflow-hidden bg-obsidian"
          style={{
            clipPath: "polygon(0 0, 100% 0, 84% 100%, 0 100%)",
          }}
        >
          <img
            src={investigationSceneImg}
            alt="Forensic investigator desk with magnifying glass over fingerprint, caution tape, and evidence photographs"
            className="h-full w-full object-cover object-center select-none"
          />

          {/* Subtle top & bottom dark vignettes so typography never clashes with photo */}
          <div
            aria-hidden="true"
            className="absolute inset-0 pointer-events-none"
            style={{
              background:
                "linear-gradient(180deg, rgba(23,23,23,0.85) 0%, rgba(23,23,23,0.16) 30%, rgba(23,23,23,0.12) 64%, rgba(23,23,23,0.94) 100%)",
            }}
          />

          {/* Top-Left Brand Lockup with Gold Justice Shield */}
          <div className="absolute top-8 left-9 right-24 flex items-center gap-3.5">
            <img
              src={goldJusticeShieldImg}
              alt="CyberSleuth AI Justice Shield"
              className="h-14 w-auto object-contain drop-shadow-[0_4px_12px_rgba(0,0,0,0.7)]"
            />
            <div className="leading-tight">
              <div className="flex items-center gap-2">
                <span className="text-xl font-semibold tracking-[0.16em] uppercase text-ivory">
                  CyberSleuth
                </span>
                <span className="text-xs font-mono font-semibold px-1.5 py-0.5 border border-champagne text-champagne bg-obsidian/70 rounded-sm">
                  AI
                </span>
              </div>
              <p className="text-[11px] font-mono uppercase tracking-[0.18em] text-champagne mt-1">
                Cybercrime Investigation &amp; Intelligence
              </p>
            </div>
          </div>

          {/* Bottom-Left Case Integrity Caption */}
          <div className="absolute bottom-7 left-9 max-w-[390px] space-y-2">
            <div className="inline-flex items-center gap-2 px-2.5 py-1 bg-obsidian/80 border border-champagne/50 rounded-sm text-[11px] font-mono text-champagne">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>SHA-256 Chain-of-Custody &bull; Case-Isolated</span>
            </div>
            <p className="text-xs text-ivory/90 leading-relaxed">
              Offline forensic workstation supporting CDR, IPDR, CAF, and
              financial correlation. Investigation-support tool only; analytical
              leads require officer verification.
            </p>
          </div>
        </aside>

        {/* Champagne Hairline Diagonal Seam Overlay */}
        <svg
          aria-hidden="true"
          viewBox="0 0 100 100"
          preserveAspectRatio="none"
          className="hidden lg:block pointer-events-none absolute inset-y-0 left-0 w-[57%] h-full z-20"
        >
          <line
            x1="100"
            y1="0"
            x2="84"
            y2="100"
            stroke="#B99A65"
            strokeWidth="0.45"
          />
        </svg>

        {/* Right Warm Ivory Authentication Panel */}
        <main className="relative z-20 flex-1 flex items-center justify-center px-6 py-8 lg:pl-2 lg:pr-12">
          <div className="w-full max-w-[410px] space-y-6">
            {/* Centered Emblem & Authoritative Title Hierarchy */}
            <div className="text-center space-y-2.5">
              <div className="flex justify-center">
                <img
                  src={goldJusticeShieldImg}
                  alt="CyberSleuth AI Emblem"
                  className="h-16 w-auto object-contain drop-shadow-[0_3px_10px_rgba(23,23,23,0.18)]"
                />
              </div>
              <div className="space-y-1">
                <p className="text-[11px] font-mono uppercase tracking-[0.22em] text-obsidian/70 font-semibold">
                  {isBootstrapMode
                    ? "First-Time Workstation Setup"
                    : "Authorized Operator Portal"}
                </p>
                <h1 className="text-3xl font-semibold tracking-tight text-obsidian">
                  {isBootstrapMode ? "Initialize Administrator" : "CyberSleuth AI"}
                </h1>
                <p className="text-xs text-obsidian/70 leading-relaxed max-w-sm mx-auto">
                  {isBootstrapMode
                    ? "Provision the initial Police Administrator account to manage investigators and audit logs."
                    : "Sign in with your assigned officer or administrator credentials to access the local workstation."}
                </p>
              </div>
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

            {/* Elevated Warm Ivory Credential Card */}
            <div className="bg-ivory/95 border border-stone/70 rounded-sm p-6 sm:p-7 shadow-[0_14px_34px_rgba(23,23,23,0.12)]">
              {isBootstrapMode ? (
                <form
                  onSubmit={handleBootstrapSubmit}
                  className="space-y-3.5"
                  noValidate
                >
                  <Input
                    label="Administrator Username"
                    surface="ivory"
                    autoComplete="username"
                    placeholder="e.g. sys_admin"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />
                  <Input
                    label="Full Name"
                    surface="ivory"
                    placeholder="e.g. Rajeshwari S"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    required
                  />
                  <Input
                    label="Service / Badge ID (Optional)"
                    surface="ivory"
                    placeholder="e.g. CYB-ADM-01"
                    value={badgeNumber}
                    onChange={(e) => setBadgeNumber(e.target.value)}
                  />
                  <Input
                    label="Password"
                    surface="ivory"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    placeholder="Min 10 chars (upper, lower, number)"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    required
                  />
                  <Input
                    label="Confirm Password"
                    surface="ivory"
                    type={showPassword ? "text" : "password"}
                    autoComplete="new-password"
                    placeholder="Re-enter password"
                    value={confirmPassword}
                    onChange={(e) => setConfirmPassword(e.target.value)}
                    required
                  />
                  <label className="flex items-center gap-2 text-xs text-obsidian/80 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={showPassword}
                      onChange={(e) => setShowPassword(e.target.checked)}
                      className="accent-obsidian"
                    />
                    Show password characters
                  </label>
                  <Button
                    type="submit"
                    variant="danger"
                    size="lg"
                    isLoading={isSubmitting}
                    disabled={!backendReachable}
                    className="w-full"
                  >
                    Provision Administrator Account
                  </Button>
                </form>
              ) : (
                <form
                  onSubmit={handleLoginSubmit}
                  className="space-y-4"
                  noValidate
                >
                  <Input
                    label="Operator Username"
                    surface="ivory"
                    autoComplete="username"
                    placeholder="Enter assigned username"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    required
                  />

                  <div className="relative">
                    <Input
                      label="Password"
                      surface="ivory"
                      type={showPassword ? "text" : "password"}
                      autoComplete="current-password"
                      placeholder="Enter password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      required
                    />
                    <button
                      type="button"
                      aria-label={
                        showPassword ? "Hide password" : "Show password"
                      }
                      onClick={() => setShowPassword((prev) => !prev)}
                      className="absolute right-2.5 top-[29px] p-1.5 text-obsidian/70 hover:text-obsidian rounded-sm"
                    >
                      {showPassword ? (
                        <EyeOff className="h-4 w-4" aria-hidden="true" />
                      ) : (
                        <Eye className="h-4 w-4" aria-hidden="true" />
                      )}
                    </button>
                  </div>

                  <div className="pt-1">
                    <Button
                      type="submit"
                      variant="danger"
                      size="lg"
                      isLoading={isSubmitting}
                      disabled={!backendReachable}
                      leftIcon={<Lock className="h-4 w-4" aria-hidden="true" />}
                      className="w-full tracking-wide shadow-sm"
                    >
                      Sign In to Workstation
                    </Button>
                  </div>
                </form>
              )}
            </div>

            <p className="text-[11px] font-mono text-obsidian/65 text-center whitespace-nowrap">
              Role-enforced access &bull; Append-only audit &bull; 30m inactivity lock
            </p>
          </div>
        </main>
      </div>

      {/* Bottom Workstation System Status Bar */}
      <footer className="relative z-30 h-10 bg-obsidian text-ivory border-t border-champagne/40 px-6 flex items-center justify-between text-[11px] font-mono">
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
