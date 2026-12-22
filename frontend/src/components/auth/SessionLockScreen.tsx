import React, { useState } from "react";
import { Lock, LogOut } from "lucide-react";
import { BrandMark } from "../layout/BrandMark";
import { AlertBanner, Badge, Button, Input } from "../ui";
import { unlockSessionApi } from "../../lib/api";
import type { SessionStateResponse, UserSummary } from "../../types/auth";

interface SessionLockScreenProps {
  user: UserSummary;
  token: string;
  inactivityMinutes: number;
  onUnlocked: (state: SessionStateResponse) => void;
  onSignOut: () => Promise<void>;
}

export const SessionLockScreen: React.FC<SessionLockScreenProps> = ({
  user,
  token,
  inactivityMinutes,
  onUnlocked,
  onSignOut,
}) => {
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const handleUnlock = async (event: React.FormEvent) => {
    event.preventDefault();
    setError(null);
    if (!password) {
      setError("Enter your password to unlock the session.");
      return;
    }

    setIsSubmitting(true);
    try {
      const updated = await unlockSessionApi(token, password);
      setPassword("");
      onUnlocked(updated);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to unlock session.",
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-navy-950 text-slate-100 flex items-center justify-center p-6 cs-forensic-dots">
      <div className="w-full max-w-md space-y-6 cs-fade-in">
        <div className="flex items-center justify-between">
          <BrandMark subtitle="Session Locked" />
          <Badge tone="warning" mono>
            LOCKED ({inactivityMinutes}m POLICY)
          </Badge>
        </div>

        <div className="cs-glass-card rounded-xl p-6 space-y-5 shadow-elevated">
          <div className="flex items-start gap-3">
            <div className="p-2.5 bg-navy-900 border border-amber-500/40 rounded-lg text-amber-400">
              <Lock className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h1 className="text-lg font-semibold text-white">
                Workstation Locked
              </h1>
              <p className="text-xs text-slate-400 mt-1">
                Active case and administrative data are masked. Re-verify your
                credentials to resume.
              </p>
            </div>
          </div>

          <div className="bg-navy-950/90 border border-slate-700/70 rounded-lg px-4 py-3 text-xs space-y-1">
            <p className="text-white font-medium">{user.full_name}</p>
            <p className="font-mono text-slate-400">
              @{user.username} &bull;{" "}
              {user.role === "administrator"
                ? "Police Administrator"
                : "Investigating Officer"}
              {user.badge_number ? ` • ${user.badge_number}` : ""}
            </p>
          </div>

          {error && (
            <AlertBanner
              tone="critical"
              title="Unlock Failed"
              message={error}
            />
          )}

          <form onSubmit={handleUnlock} className="space-y-4">
            <Input
              label="Operator Password"
              type="password"
              autoComplete="current-password"
              placeholder="Enter password to unlock"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
            <div className="flex items-center gap-3">
              <Button
                type="submit"
                variant="primary"
                isLoading={isSubmitting}
                className="flex-1"
              >
                Unlock Workstation
              </Button>
              <Button
                type="button"
                variant="secondary"
                leftIcon={<LogOut className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => void onSignOut()}
              >
                Sign Out
              </Button>
            </div>
          </form>
        </div>
      </div>
    </div>
  );
};
