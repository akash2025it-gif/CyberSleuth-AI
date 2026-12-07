import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw, ShieldCheck } from "lucide-react";
import { BrandMark } from "./components/layout/BrandMark";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Input,
  Panel,
  StatusPill,
  type DataTableColumn,
} from "./components/ui";
import { PALETTE } from "./design-system/tokens";
import { fetchSystemHealth } from "./lib/api";
import type { SystemHealth } from "./types/system";

interface PaletteTokenRow {
  name: string;
  hex: string;
  usage: string;
}

const PALETTE_ROWS: PaletteTokenRow[] = [
  {
    name: "Obsidian",
    hex: PALETTE.obsidian,
    usage: "Primary workstation canvas & high-contrast dark ink on Warm Ivory",
  },
  {
    name: "Graphite",
    hex: PALETTE.graphite,
    usage: "Elevated forensic panels, navigation rails & modal containers",
  },
  {
    name: "Warm Ivory",
    hex: PALETTE.warmIvory,
    usage: "Evidence tables, structured forms & document preview surfaces",
  },
  {
    name: "Champagne",
    hex: PALETTE.champagne,
    usage: "Selected actions, active states, focus rings & forensic highlights",
  },
  {
    name: "Stone",
    hex: PALETTE.stone,
    usage: "Secondary metadata, table captions & subtle structural borders",
  },
  {
    name: "Muted Crimson",
    hex: PALETTE.mutedCrimson,
    usage: "Critical integrity alerts, failed checks & destructive warnings only",
  },
];

export const App: React.FC = () => {
  const [health, setHealth] = useState<SystemHealth | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);
  const [isChecking, setIsChecking] = useState<boolean>(false);

  const checkHealth = useCallback(async () => {
    setIsChecking(true);
    setHealthError(null);
    const controller = new AbortController();
    try {
      const result = await fetchSystemHealth(controller.signal);
      setHealth(result);
    } catch (err) {
      setHealth(null);
      setHealthError(
        err instanceof Error
          ? err.message
          : "Local FastAPI backend is not running.",
      );
    } finally {
      setIsChecking(false);
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const columns: DataTableColumn<PaletteTokenRow>[] = [
    {
      key: "swatch",
      header: "Swatch",
      render: (row) => (
        <span
          aria-label={`${row.name} colour swatch`}
          className="inline-block h-4 w-8 border border-obsidian/30 rounded-sm align-middle"
          style={{ backgroundColor: row.hex }}
        />
      ),
    },
    {
      key: "name",
      header: "Token",
      render: (row) => <span className="font-semibold">{row.name}</span>,
    },
    {
      key: "hex",
      header: "Hex Value",
      mono: true,
      render: (row) => row.hex,
    },
    {
      key: "usage",
      header: "Workstation Surface Role",
      render: (row) => row.usage,
    },
  ];

  const dbPillState: "ok" | "warning" | "critical" =
    health?.database_status === "connected"
      ? "ok"
      : health?.database_status === "not_configured"
        ? "warning"
        : "critical";

  return (
    <div className="min-h-screen bg-obsidian text-ivory flex flex-col">
      <header className="border-b border-stone/20 bg-graphite px-6 py-4">
        <div className="max-w-7xl mx-auto flex flex-wrap items-center justify-between gap-4">
          <BrandMark />
          <div className="flex flex-wrap items-center gap-2.5">
            <StatusPill
              label="Mode"
              value={health ? (health.offline_mode ? "Offline" : "Local") : "Local"}
              state="ok"
            />
            <StatusPill
              label="PostgreSQL"
              value={health ? health.database_status : healthError ? "backend offline" : "checking"}
              state={health ? dbPillState : "warning"}
            />
            <StatusPill
              label="Local AI"
              value={health ? health.model_status : "unverified"}
              state={health?.model_status === "available" ? "ok" : "warning"}
            />
            <Button
              variant="secondary"
              size="sm"
              isLoading={isChecking}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => void checkHealth()}
            >
              Verify Backend
            </Button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-6 py-8 space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Badge tone="accent" mono>
                MILESTONE 1 — FOUNDATION
              </Badge>
              <Badge tone="neutral" mono>
                DESIGN SYSTEM v0.1
              </Badge>
            </div>
            <h1 className="mt-2 text-xl font-semibold tracking-tight text-ivory">
              Forensic Workstation Design System &amp; Runtime Readiness
            </h1>
            <p className="mt-1 text-xs text-stone">
              Investigation-support platform. Analytical outputs require Investigating Officer verification and never automatically assert guilt.
            </p>
          </div>
        </div>

        {healthError && (
          <AlertBanner
            tone="warning"
            title="Local Backend Service Not Reachable"
            message={`${healthError}. Start the FastAPI server on 127.0.0.1:8741 to inspect live PostgreSQL and local model availability.`}
          />
        )}

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
          <div className="lg:col-span-2 space-y-6">
            <Panel
              title="Approved Colour & Evidence Table Surface"
              subtitle="Warm Ivory (#F5F1E8) table surface engineered for high-contrast evidence scanning."
            >
              <DataTable
                caption="Approved CyberSleuth AI colour palette tokens"
                columns={columns}
                rows={PALETTE_ROWS}
                getRowKey={(row) => row.name}
              />
            </Panel>

            <Panel
              title="Case Workspace Status (Honest Empty State)"
              subtitle="Authentication (Milestone 2) and Case Management (Milestone 3) have not been activated yet."
            >
              <EmptyState
                icon={<ShieldCheck className="h-5 w-5" aria-hidden="true" />}
                title="No Active Investigation Cases Loaded"
                description="CyberSleuth AI never displays fabricated case statistics or placeholder investigation records. Real cases will appear here once authentication and case intake are completed in Milestones 2–3."
              />
            </Panel>
          </div>

          <div className="space-y-6">
            <Panel
              title="Form & Alert Primitives"
              subtitle="Verified accessible inputs, button hierarchy, and forensic alert states."
            >
              <div className="space-y-4">
                <Input
                  label="Sample Crime Number Format"
                  placeholder="e.g. CR-2026-0042"
                  helperText="Read-only design system preview field"
                  readOnly
                  value=""
                />
                <div className="flex flex-wrap gap-2">
                  <Button variant="primary" size="sm">
                    Primary Action
                  </Button>
                  <Button variant="secondary" size="sm">
                    Secondary
                  </Button>
                  <Button variant="danger" size="sm">
                    Critical
                  </Button>
                </div>
                <AlertBanner
                  tone="critical"
                  title="Integrity Alert Preview"
                  message="Muted Crimson (#8D3939) is reserved strictly for SHA-256 mismatches, unauthorized access, and critical failures."
                />
              </div>
            </Panel>
          </div>
        </div>
      </main>
    </div>
  );
};

export default App;
