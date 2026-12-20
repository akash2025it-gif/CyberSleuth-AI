import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileText,
  FolderOpen,
  FolderUp,
  Network,
  RefreshCw,
  ShieldAlert,
} from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  type DataTableColumn,
} from "../ui";
import type {
  CaseBrief,
  IOCommandCentreData,
  UserSummary,
} from "../../types/auth";
import type { AppRouteKey } from "../layout/WorkstationShell";

interface IOCommandCentreProps {
  user: UserSummary;
  data: IOCommandCentreData | null;
  isLoading: boolean;
  error: string | null;
  onRefresh: () => void;
  onNavigate: (route: AppRouteKey) => void;
  onOpenCase: (caseId: string) => void;
  onCreateNewCase: () => void;
  onOpenSampleCase?: () => void;
  isLoadingSampleCase?: boolean;
}

export const IOCommandCentre: React.FC<IOCommandCentreProps> = ({
  user,
  data,
  isLoading,
  error,
  onRefresh,
  onNavigate,
  onOpenCase,
  onCreateNewCase,
  onOpenSampleCase,
  isLoadingSampleCase = false,
}) => {
  const recentCases = data?.recent_cases ?? [];
  const pendingItems = data?.pending_evidence_items ?? [];
  const activities = data?.recent_activities ?? [];
  const leadCase = recentCases[0] ?? null;
  const warningsCount = data?.processing_warnings_count ?? 0;
  const pendingCount = data?.pending_evidence_reviews_count ?? 0;

  const caseColumns: DataTableColumn<CaseBrief>[] = [
    {
      key: "crime_number",
      header: "Dossier No.",
      mono: true,
      render: (row) => (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => onOpenCase(row.id)}
            className="font-semibold text-obsidian hover:text-crimson hover:underline text-left"
          >
            {row.crime_number}
          </button>
          {row.crime_number.includes("DEMO") && (
            <Badge tone="accent" mono>
              SYNTHETIC
            </Badge>
          )}
        </div>
      ),
    },
    {
      key: "title",
      header: "Offence & Jurisdiction",
      render: (row) => (
        <div>
          <p className="font-medium text-obsidian">{row.title}</p>
          <p className="text-[11px] text-obsidian/65">
            {row.police_station}, {row.district}
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone="ivory" mono>
          {row.status.replace(/_/g, " ").toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "updated",
      header: "Updated",
      mono: true,
      render: (row) => new Date(row.updated_at).toLocaleDateString(),
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Editorial Investigation Desk Header */}
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-stone/35 pb-4">
        <div>
          <p className="cs-eyebrow text-burgundy">
            Investigating Officer Desk &bull; Case Triage
          </p>
          <h1 className="text-2xl sm:text-3xl font-sans font-bold text-obsidian tracking-tight mt-1">
            IO Command Centre
          </h1>
          <p className="text-xs sm:text-sm text-obsidian/70 mt-1">
            Active operator:{" "}
            {user.rank_title ? `${user.rank_title} ` : ""}
            <span className="font-semibold text-obsidian">{user.full_name}</span>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="danger"
            size="sm"
            className="bg-[#672323] hover:bg-[#531B1B]"
            leftIcon={<FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={onCreateNewCase}
          >
            New Case
          </Button>
          <Button
            variant="ivory"
            size="sm"
            isLoading={isLoading}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={onRefresh}
          >
            Refresh Workspace
          </Button>
        </div>
      </div>

      {error && (
        <AlertBanner
          tone="critical"
          title="Unable to Load Command Centre Data"
          message={error}
        />
      )}

      {/* Integrated Forensic Workload Strip (Replaces Generic KPI Cards) */}
      <section
        aria-label="Investigation Workload Telemetry"
        className="bg-obsidian text-ivory border border-stone/25 rounded-sm grid grid-cols-2 lg:grid-cols-4 divide-y lg:divide-y-0 lg:divide-x divide-stone/15"
      >
        <button
          type="button"
          onClick={() => onNavigate("io-cases")}
          className="text-left px-5 py-4 hover:bg-graphite/60 transition-colors"
        >
          <span className="cs-eyebrow text-stone block">Total Dossiers</span>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-mono font-semibold tabular-nums text-ivory">
              {data ? data.total_cases_count : "—"}
            </span>
            <FolderOpen className="h-4 w-4 text-champagne" aria-hidden="true" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-cases")}
          className="text-left px-5 py-4 hover:bg-graphite/60 transition-colors"
        >
          <span className="cs-eyebrow text-stone block">Active Investigations</span>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-mono font-semibold tabular-nums text-champagne">
              {data ? data.active_investigations_count : "—"}
            </span>
            <CheckCircle2 className="h-4 w-4 text-champagne" aria-hidden="true" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-evidence")}
          className="text-left px-5 py-4 hover:bg-graphite/60 transition-colors"
        >
          <span className="cs-eyebrow text-stone block">Evidence Queue</span>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span className="text-2xl font-mono font-semibold tabular-nums text-ivory">
              {data ? pendingCount : "—"}
            </span>
            <Clock className="h-4 w-4 text-stone" aria-hidden="true" />
          </div>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-evidence")}
          className="text-left px-5 py-4 hover:bg-graphite/60 transition-colors"
        >
          <span className="cs-eyebrow text-stone block">Processing Alerts</span>
          <div className="mt-1.5 flex items-baseline justify-between">
            <span
              className={`text-2xl font-mono font-semibold tabular-nums ${
                warningsCount > 0 ? "text-crimson" : "text-ivory"
              }`}
            >
              {data ? warningsCount : "—"}
            </span>
            <AlertTriangle
              className={`h-4 w-4 ${warningsCount > 0 ? "text-crimson" : "text-stone"}`}
              aria-hidden="true"
            />
          </div>
        </button>
      </section>

      {/* Main Asymmetric Workstation Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 space-y-6">
          {/* Active Investigation Lead Dossier */}
          {leadCase && (
            <section className="bg-paper border border-stone/40 border-l-4 border-l-burgundy rounded-sm p-5 shadow-panel space-y-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="cs-eyebrow text-burgundy">
                      Primary Active Dossier
                    </span>
                    {leadCase.crime_number.includes("DEMO") && (
                      <Badge tone="accent" mono>
                        SYNTHETIC DEMO DATA
                      </Badge>
                    )}
                    <Badge tone="ivory" mono>
                      {leadCase.status.replace(/_/g, " ").toUpperCase()}
                    </Badge>
                  </div>
                  <h2 className="text-lg font-bold text-obsidian mt-1.5">
                    {leadCase.crime_number} &mdash; {leadCase.title}
                  </h2>
                  <p className="text-xs text-obsidian/70 mt-0.5">
                    {leadCase.police_station}, {leadCase.district} &bull; Last updated{" "}
                    {new Date(leadCase.updated_at).toLocaleString()}
                  </p>
                </div>

                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => onOpenCase(leadCase.id)}
                >
                  <span className="inline-flex items-center gap-1.5">
                    <span>Open Case Dossier</span>
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </span>
                </Button>
              </div>

              {/* Next Actions Strip */}
              <div className="pt-3 border-t border-stone/25 flex flex-wrap items-center gap-2">
                <span className="cs-eyebrow text-obsidian/60 mr-1">
                  Next Actions:
                </span>
                <Button
                  variant="ivory"
                  size="sm"
                  leftIcon={<FolderUp className="h-3.5 w-3.5" aria-hidden="true" />}
                  onClick={() => onNavigate("io-evidence")}
                >
                  Evidence Vault
                </Button>
                <Button
                  variant="ivory"
                  size="sm"
                  leftIcon={<Network className="h-3.5 w-3.5" aria-hidden="true" />}
                  onClick={() => onNavigate("io-ai-assistant")}
                >
                  Graph &amp; Verify Findings
                </Button>
                <Button
                  variant="ivory"
                  size="sm"
                  leftIcon={<FileText className="h-3.5 w-3.5" aria-hidden="true" />}
                  onClick={() => onNavigate("io-reports")}
                >
                  Prepare Report
                </Button>
              </div>
            </section>
          )}

          {/* Recently Accessed Cases */}
          <section className="bg-paper/95 border border-stone/40 rounded-sm shadow-panel overflow-hidden">
            <div className="px-5 py-3.5 border-b border-stone/25 flex items-center justify-between">
              <div>
                <p className="cs-eyebrow text-obsidian/60">Case Registry</p>
                <h2 className="text-sm font-semibold text-obsidian mt-0.5">
                  Recently Accessed Investigations
                </h2>
              </div>
              <button
                type="button"
                onClick={() => onNavigate("io-cases")}
                className="inline-flex items-center gap-1 text-xs font-medium text-burgundy hover:underline"
              >
                <span>View All Cases</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            <div className="p-4">
              {recentCases.length === 0 && !isLoading ? (
                <EmptyState
                  surface="ivory"
                  icon={<FolderOpen className="h-5 w-5" aria-hidden="true" />}
                  title="No Active Investigations Assigned"
                  description="Zero cases exist in the database for your account. Create a new case or open the synthetic UPI fraud demonstration case."
                  action={
                    <div className="flex flex-wrap items-center justify-center gap-2">
                      <Button
                        variant="danger"
                        size="md"
                        leftIcon={<FilePlus2 className="h-4 w-4" aria-hidden="true" />}
                        onClick={onCreateNewCase}
                        className="bg-[#672323] hover:bg-[#531B1B]"
                      >
                        New Case
                      </Button>
                      {onOpenSampleCase && (
                        <Button
                          variant="ivory"
                          size="md"
                          isLoading={isLoadingSampleCase}
                          leftIcon={<Network className="h-4 w-4" aria-hidden="true" />}
                          onClick={onOpenSampleCase}
                        >
                          Open Sample UPI Fraud Case
                        </Button>
                      )}
                    </div>
                  }
                />
              ) : (
                <DataTable
                  caption="Assigned cybercrime investigation cases"
                  columns={caseColumns}
                  rows={recentCases}
                  getRowKey={(row) => row.id}
                  isLoading={isLoading && !data}
                />
              )}
            </div>
          </section>

          {/* Evidence Activity & Recent Investigation Events */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="bg-paper/95 border border-stone/40 rounded-sm p-5 shadow-panel">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="cs-eyebrow text-obsidian/60">Intake &amp; Integrity</p>
                  <h2 className="text-sm font-semibold text-obsidian mt-0.5">
                    Evidence Processing Activity
                  </h2>
                </div>
                <Badge tone={pendingItems.length > 0 ? "accent" : "ivory"} mono>
                  {pendingItems.length} QUEUED
                </Badge>
              </div>
              {pendingItems.length === 0 ? (
                <p className="text-xs text-obsidian/65 leading-relaxed">
                  All uploaded evidence files have completed intake or have no active processing warnings.
                </p>
              ) : (
                <ul className="space-y-2.5 text-xs">
                  {pendingItems.map((item) => (
                    <li
                      key={item.id}
                      className="flex items-center justify-between gap-2 pb-2 border-b border-stone/20 last:border-b-0"
                    >
                      <span className="font-mono text-obsidian truncate">
                        {item.original_filename}
                      </span>
                      <Badge tone="ivory" mono>
                        {item.processing_status}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="bg-paper/95 border border-stone/40 rounded-sm p-5 shadow-panel">
              <div className="flex items-center justify-between mb-3">
                <div>
                  <p className="cs-eyebrow text-obsidian/60">Chronological Log</p>
                  <h2 className="text-sm font-semibold text-obsidian mt-0.5">
                    Recent Investigation Events
                  </h2>
                </div>
              </div>
              {activities.length === 0 ? (
                <p className="text-xs text-obsidian/65 leading-relaxed">
                  Case creation, evidence intake, verification, and report events appear here chronologically.
                </p>
              ) : (
                <ul className="space-y-2.5 text-xs">
                  {activities.slice(0, 5).map((act) => (
                    <li
                      key={act.id}
                      className="border-l-2 border-champagne pl-2.5"
                    >
                      <p className="font-medium text-obsidian">{act.summary}</p>
                      <p className="text-[11px] font-mono text-obsidian/60">
                        {new Date(act.created_at).toLocaleString()}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>

        {/* Right Desk Rail: Alerts, Verification Triage, Quick Actions, System */}
        <div className="lg:col-span-4 space-y-6">
          <section className="bg-obsidian text-ivory border border-stone/25 rounded-sm p-5 shadow-panel space-y-3">
            <div className="flex items-center justify-between">
              <span className="cs-eyebrow text-champagne">
                Alerts &amp; Officer Verification
              </span>
              <ShieldAlert className="h-4 w-4 text-champagne" aria-hidden="true" />
            </div>
            <p className="text-xs text-ivory/85 leading-relaxed">
              {warningsCount > 0
                ? `${warningsCount} evidence file(s) carry parsing or integrity warnings requiring officer inspection.`
                : "Review extracted entity links in the Relationship Graph and mark findings as Officer Verified before generating formal reports."}
            </p>
            <Button
              variant="primary"
              size="sm"
              className="w-full"
              leftIcon={<Bot className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => onNavigate("io-ai-assistant")}
            >
              Open Intelligence &amp; Verification
            </Button>
          </section>

          <section className="bg-paper/95 border border-stone/40 rounded-sm p-5 shadow-panel space-y-2.5">
            <p className="cs-eyebrow text-obsidian/60">Direct Workflows</p>
            <h2 className="text-sm font-semibold text-obsidian pb-1">
              Quick Actions
            </h2>

            {onOpenSampleCase && (
              <Button
                variant="ivory"
                size="md"
                className="w-full border-champagne/70 justify-start"
                isLoading={isLoadingSampleCase}
                leftIcon={<Network className="h-4 w-4 text-burgundy" aria-hidden="true" />}
                onClick={onOpenSampleCase}
              >
                Open Sample UPI Fraud Case
              </Button>
            )}

            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<FolderUp className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-evidence")}
            >
              Upload Evidence
            </Button>

            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<Network className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-ai-assistant")}
            >
              View Intelligence
            </Button>

            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<FileText className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-reports")}
            >
              Generate Report
            </Button>
          </section>

          <section className="bg-paper/95 border border-stone/40 rounded-sm p-5 shadow-panel space-y-2.5 text-xs">
            <p className="cs-eyebrow text-obsidian/60">Runtime Telemetry</p>
            <h2 className="text-sm font-semibold text-obsidian">
              Workstation Status
            </h2>
            <div className="flex justify-between py-1.5 border-b border-stone/20">
              <span className="text-obsidian/70">Operation Mode</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.offline_mode ? "Offline Enforced" : "Web / Local"}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-stone/20">
              <span className="text-obsidian/70">PostgreSQL</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.database_status ?? "—"}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-obsidian/70">AI Engine</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.model_status === "available"
                  ? "Local GGUF Ready"
                  : "Deterministic Retrieval"}
              </span>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
