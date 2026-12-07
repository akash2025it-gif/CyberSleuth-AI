import React, { useState } from "react";
import {
  Database,
  Eye,
  EyeOff,
  HardDrive,
  Lock,
  ShieldCheck,
  WifiOff,
} from "lucide-react";
import { BrandMark } from "../layout/BrandMark";
import { AlertBanner, Badge, Button, Input } from "../ui";
import { ApiError, bootstrapInitialAdmin, loginWithCredentials } from "../../lib/api";
import type { AuthResponse, SetupStatus } from "../../types/auth";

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

  // Login state
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);

  // Initial administrator setup state
  const [fullName, setFullName] = useState("");
  const [badgeNumber, setBadgeNumber] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");

  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [successMessage, setSuccessMessage] = useState<string | null>(null);

  const handleLoginSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setErrorMessage(null);
    setSuccessMessage(null);

    if (!username.trim() || !password) {
      setErrorMessage("Enter both username and password to unlock the workstation.");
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

  const dbStatus = setupStatus?.database_status ?? (backendReachable ? "checking" : "unreachable");

  return (
    <div className="min-h-screen bg-obsidian text-ivory flex flex-col lg:flex-row">
      {/* Left Architectural Forensic Dossier Column */}
      <aside className="lg:w-[48%] bg-graphite border-b lg:border-b-0 lg:border-r border-stone/20 p-8 lg:p-12 flex flex-col justify-between">
        <div className="space-y-8">
          <div className="flex items-center justify-between gap-4">
            <BrandMark size={38} />
            <Badge tone="accent" mono>
              LOCAL WORKSTATION
            </Badge>
          </div>

          <div className="space-y-4 pt-4">
            <p className="text-[11px] font-mono uppercase tracking-[0.22em] text-champagne">
              Cybercrime Investigation &amp; Intelligence
            </p>
            <h1 className="text-3xl lg:text-4xl font-semibold tracking-tight text-ivory leading-tight">
              Evidence-grounded digital forensics without cloud exposure.
            </h1>
            <p className="text-sm text-stone leading-relaxed max-w-xl">
              Authorized Investigating Officers and Police Administrators operate
              strictly within isolated local workspaces with SHA-256 chain-of-custody
              verification, role-enforced boundaries, and append-only audit trails.
            </p>
          </div>

          {/* Real Workstation Posture Telemetry */}
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-2">
            <div className="bg-obsidian/70 border border-stone/20 rounded-sm p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs text-champagne font-medium">
                <WifiOff className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Offline Execution</span>
              </div>
              <p className="text-xs text-stone">
                Zero external AI API calls or remote telemetry permitted.
              </p>
            </div>
            <div className="bg-obsidian/70 border border-stone/20 rounded-sm p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs text-champagne font-medium">
                <Database className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Local Database</span>
              </div>
              <p className="text-xs font-mono text-ivory">
                {dbStatus}
              </p>
            </div>
            <div className="bg-obsidian/70 border border-stone/20 rounded-sm p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs text-champagne font-medium">
                <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Evidence Integrity</span>
              </div>
              <p className="text-xs text-stone">
                Original files remain untouched; SHA-256 verified pre-parse.
              </p>
            </div>
            <div className="bg-obsidian/70 border border-stone/20 rounded-sm p-4 space-y-1.5">
              <div className="flex items-center gap-2 text-xs text-champagne font-medium">
                <HardDrive className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Inactivity Guard</span>
              </div>
              <p className="text-xs text-stone">
                Automatic workstation lock after 30 minutes of inactivity.
              </p>
            </div>
          </div>
        </div>

        <footer className="pt-8 mt-8 border-t border-stone/15 space-y-2">
          <p className="text-[11px] uppercase tracking-wider text-champagne font-medium">
            Investigation-Support Boundary
          </p>
          <p className="text-xs text-stone leading-relaxed">
            This platform assists authorized investigation workflows. Analytical
            correlations are investigative leads only and never automatically
            assert guilt or replace judicial verification.
          </p>
        </footer>
      </aside>

      {/* Right Focused Credential Surface */}
      <main className="flex-1 flex items-center justify-center p-6 sm:p-10 lg:p-16 bg-obsidian">
        <div className="w-full max-w-md space-y-6">
          <div className="space-y-2">
            <div className="flex items-center gap-2">
              <Lock className="h-4 w-4 text-champagne" aria-hidden="true" />
              <span className="text-[11px] font-mono uppercase tracking-[0.18em] text-champagne">
                {isBootstrapMode
                  ? "First-Time Workstation Provisioning"
                  : "Authorized Operator Sign-In"}
              </span>
            </div>
            <h2 className="text-2xl font-semibold text-ivory tracking-tight">
              {isBootstrapMode
                ? "Create Initial Administrator"
                : "Sign in to CyberSleuth AI"}
            </h2>
            <p className="text-xs text-stone leading-relaxed">
              {isBootstrapMode
                ? "No accounts exist in the local database yet. Provision the initial Police Administrator account to configure users and workstation security."
                : "Authenticate with your assigned workstation credentials. All sign-in events are recorded in the append-only audit ledger."}
            </p>
          </div>

          {!backendReachable && (
            <AlertBanner
              tone="critical"
              title="Local Backend Service Unreachable"
              message="Start the local FastAPI backend on 127.0.0.1:8741 before signing in."
            />
          )}

          {backendReachable && setupStatus?.database_status !== "connected" && (
            <AlertBanner
              tone="critical"
              title="Local Database Unavailable"
              message={`Database status is '${setupStatus?.database_status}'. Configure PostgreSQL in .env and run Alembic migrations.`}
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

          <div className="bg-ivory text-obsidian border border-stone/60 rounded-sm p-6 sm:p-7 shadow-elevated">
            {isBootstrapMode ? (
              <form onSubmit={handleBootstrapSubmit} className="space-y-4" noValidate>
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
                  variant="primary"
                  size="lg"
                  isLoading={isSubmitting}
                  disabled={!backendReachable}
                  className="w-full"
                >
                  Provision Administrator Account
                </Button>
              </form>
            ) : (
              <form onSubmit={handleLoginSubmit} className="space-y-4" noValidate>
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
                    aria-label={showPassword ? "Hide password" : "Show password"}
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
                    variant="primary"
                    size="lg"
                    isLoading={isSubmitting}
                    disabled={!backendReachable}
                    className="w-full"
                  >
                    Authenticate &amp; Enter Workstation
                  </Button>
                </div>
              </form>
            )}
          </div>

          <p className="text-[11px] font-mono text-stone text-center">
            Bound strictly to localhost (127.0.0.1) &bull; Role separation enforced by backend
          </p>
        </div>
      </main>
    </div>
  );
};
