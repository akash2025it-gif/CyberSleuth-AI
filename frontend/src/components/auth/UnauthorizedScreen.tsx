import React from "react";
import { ShieldAlert } from "lucide-react";
import { Button, Panel } from "../ui";
import type { UserRole } from "../../types/auth";

interface UnauthorizedScreenProps {
  currentRole: UserRole;
  attemptedSection: string;
  onReturnHome: () => void;
}

export const UnauthorizedScreen: React.FC<UnauthorizedScreenProps> = ({
  currentRole,
  attemptedSection,
  onReturnHome,
}) => {
  return (
    <div className="max-w-xl mx-auto py-12">
      <Panel surface="graphite">
        <div className="space-y-4">
          <div className="flex items-center gap-3 text-crimson">
            <ShieldAlert className="h-6 w-6 shrink-0" aria-hidden="true" />
            <h1 className="text-lg font-semibold text-ivory">
              Unauthorized Access Restricted
            </h1>
          </div>
          <p className="text-xs text-stone leading-relaxed">
            Your assigned role (
            <span className="font-mono text-ivory">{currentRole}</span>) does
            not hold clearance for{" "}
            <span className="font-mono text-champagne">{attemptedSection}</span>
            . Separation between Investigating Officer operations and Police
            Administrator controls is strictly enforced by the backend.
          </p>
          <Button variant="primary" size="md" onClick={onReturnHome}>
            Return to Permitted Home
          </Button>
        </div>
      </Panel>
    </div>
  );
};
