import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileText,
  FolderOpen,
  FolderUp,
  Network,
  RefreshCw,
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

  const caseColumns: DataTableColumn<CaseBrief>[] = [
    {
      key: "crime_number",
      header: "Case No.",
      mono: true,
      render: (row) => (
        <button
          type="button"
          onClick={() => onOpenCase(row.id)}
          className="font-semibold text-obsidian hover:text-crimson hover:underline text-left"
        >
          {row.crime_number}
        </button>
      ),
    },
    {
      key: "title",
      header: "Offence / Description",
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
      {/* Header matching approved IO Command Centre mockup */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-sans font-bold text-obsidian tracking-tight">
            IO Command Centre
          </h1>
          <p className="text-sm text-obsidian/70 mt-1">
            Your investigation workspace &bull; Welcome,{" "}
            {user.rank_title ? `${user.rank_title} ` : ""}
            <span className="font-medium text-obsidian">{user.full_name}</span>
          </p>
        </div>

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

      {error && (
        <AlertBanner
          tone="critical"
          title="Unable to Load Command Centre Data"
          message={error}
        />
      )}

      {/* 4 KPI Metric Cards (Real Database Counts Only) */}
      <section
        aria-label="Investigation Metrics"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <button
          type="button"
          onClick={() => onNavigate("io-cases")}
          className="text-left bg-paper/95 border border-stone/35 border-l-4 border-l-obsidian rounded-md p-4 flex items-center justify-between shadow-card hover:border-obsidian/45 transition-colors"
        >
          <div>
            <p className="text-[11px] uppercase tracking-wider text-obsidian/60 font-mono">
              Total Cases
            </p>
            <p className="text-3xl font-semibold font-mono tabular-nums text-obsidian mt-1">
              {data ? data.total_cases_count : "—"}
            </p>
          </div>
          <FolderOpen className="h-5 w-5 text-obsidian/45 shrink-0" aria-hidden="true" />
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-cases")}
          className="text-left bg-paper/95 border border-stone/35 border-l-4 border-l-champagne rounded-md p-4 flex items-center justify-between shadow-card hover:border-champagne transition-colors"
        >
          <div>
            <p className="text-[11px] uppercase tracking-wider text-obsidian/60 font-mono">
              Active Cases
            </p>
            <p className="text-3xl font-semibold font-mono tabular-nums text-obsidian mt-1">
              {data ? data.active_investigations_count : "—"}
            </p>
          </div>
          <CheckCircle2 className="h-5 w-5 text-champagne shrink-0" aria-hidden="true" />
        </button>

        <div className="bg-paper/95 border border-stone/35 border-l-4 border-l-stone rounded-md p-4 flex items-center justify-between shadow-card">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-obsidian/60 font-mono">
              Pending Reviews
            </p>
            <p className="text-3xl font-semibold font-mono tabular-nums text-obsidian mt-1">
              {data ? data.pending_evidence_reviews_count : "—"}
            </p>
          </div>
          <Clock className="h-5 w-5 text-obsidian/45 shrink-0" aria-hidden="true" />
        </div>

        <div className="bg-paper/95 border border-stone/35 border-l-4 border-l-crimson rounded-md p-4 flex items-center justify-between shadow-card">
          <div>
            <p className="text-[11px] uppercase tracking-wider text-obsidian/60 font-mono">
              Warnings
            </p>
            <p className="text-3xl font-semibold font-mono tabular-nums text-obsidian mt-1">
              {data ? data.processing_warnings_count : "—"}
            </p>
          </div>
          <AlertTriangle className="h-5 w-5 text-crimson shrink-0" aria-hidden="true" />
        </div>
      </section>

      {/* Main 2-Column Content: Recent Cases + Quick Actions */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <section className="bg-white/90 border border-stone/40 rounded-lg shadow-[0_2px_10px_rgba(23,23,23,0.05)] overflow-hidden">
            <div className="px-5 py-4 border-b border-stone/25 flex items-center justify-between">
              <h2 className="text-base font-semibold text-obsidian">
                Recent Cases
              </h2>
              <button
                type="button"
                onClick={() => onNavigate("io-cases")}
                className="inline-flex items-center gap-1 text-xs font-medium text-obsidian/75 hover:text-obsidian"
              >
                <span>View All</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </div>

            <div className="p-4">
              {recentCases.length === 0 && !isLoading ? (
                <EmptyState
                  surface="ivory"
                  icon={<FolderOpen className="h-5 w-5" aria-hidden="true" />}
                  title="No Active Investigations Assigned"
                  description="Zero cases exist in the database for your account. Create a new case and manually assign its local evidence folder to begin."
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

          {/* Pending Evidence & Recent Case Activity */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
            <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-obsidian mb-3">
                Pending Evidence Reviews
              </h2>
              {pendingItems.length === 0 ? (
                <p className="text-xs text-obsidian/65 leading-relaxed">
                  No evidence files awaiting review or carrying processing
                  warnings.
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

            <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm">
              <h2 className="text-sm font-semibold text-obsidian mb-3">
                Recent Case Activity
              </h2>
              {activities.length === 0 ? (
                <p className="text-xs text-obsidian/65 leading-relaxed">
                  Case creation, evidence folder assignment, and report events
                  will appear here chronologically.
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

        {/* Right Column: Quick Actions + Workstation Readiness */}
        <div className="space-y-6">
          <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-obsidian">
              Quick Actions
            </h2>

            <Button
              variant="danger"
              size="lg"
              className="w-full bg-[#672323] hover:bg-[#531B1B]"
              leftIcon={<FilePlus2 className="h-4 w-4" aria-hidden="true" />}
              onClick={onCreateNewCase}
            >
              New Case
            </Button>

            {onOpenSampleCase && (
              <Button
                variant="ivory"
                size="md"
                className="w-full border-champagne/70"
                isLoading={isLoadingSampleCase}
                leftIcon={<Network className="h-4 w-4" aria-hidden="true" />}
                onClick={onOpenSampleCase}
              >
                Open Sample UPI Fraud Case
              </Button>
            )}

            <Button
              variant="ivory"
              size="md"
              className="w-full"
              leftIcon={<FolderUp className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-evidence")}
            >
              Upload Evidence
            </Button>

            <Button
              variant="ivory"
              size="md"
              className="w-full"
              leftIcon={<Network className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-ai-assistant")}
            >
              View Intelligence
            </Button>

            <Button
              variant="ivory"
              size="md"
              className="w-full"
              leftIcon={<FileText className="h-4 w-4" aria-hidden="true" />}
              onClick={() => onNavigate("io-reports")}
            >
              Generate Report
            </Button>
          </section>

          <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm space-y-2.5 text-xs">
            <h2 className="text-sm font-semibold text-obsidian">
              Workstation Status
            </h2>
            <div className="flex justify-between py-1.5 border-b border-stone/20">
              <span className="text-obsidian/70">Offline Mode</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.offline_mode ? "Enforced" : "Local"}
              </span>
            </div>
            <div className="flex justify-between py-1.5 border-b border-stone/20">
              <span className="text-obsidian/70">Database</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.database_status ?? "—"}
              </span>
            </div>
            <div className="flex justify-between py-1.5">
              <span className="text-obsidian/70">Local AI Model</span>
              <span className="font-mono font-medium text-obsidian">
                {data?.system_readiness.model_status ?? "—"}
              </span>
            </div>
          </section>
        </div>
      </div>
    </div>
  );
};
