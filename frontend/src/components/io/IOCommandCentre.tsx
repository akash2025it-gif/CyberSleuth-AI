import React from "react";
import {
  AlertTriangle,
  ArrowRight,
  Clock,
  FilePlus2,
  FolderOpen,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Panel,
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
}

export const IOCommandCentre: React.FC<IOCommandCentreProps> = ({
  user,
  data,
  isLoading,
  error,
  onRefresh,
  onNavigate,
}) => {
  const recentCases = data?.recent_cases ?? [];
  const pendingItems = data?.pending_evidence_items ?? [];
  const activities = data?.recent_activities ?? [];
  const latestCase = recentCases[0] ?? null;

  const caseColumns: DataTableColumn<CaseBrief>[] = [
    {
      key: "crime_number",
      header: "Crime No.",
      mono: true,
      render: (row) => <span className="font-semibold">{row.crime_number}</span>,
    },
    {
      key: "title",
      header: "Case Title",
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
      mono: true,
      render: (row) => (
        <Badge tone="ivory" mono>
          {row.status.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "evidence",
      header: "Evidence Folder",
      render: (row) =>
        row.evidence_folder_assigned ? (
          <span className="text-obsidian font-medium">Assigned</span>
        ) : (
          <span className="text-crimson font-medium">Unassigned</span>
        ),
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Welcome & Quick Actions Header */}
      <section className="bg-graphite border border-stone/20 rounded-sm p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2">
            <Badge tone="accent" mono>
              INVESTIGATION COMMAND CENTRE
            </Badge>
            {user.badge_number && (
              <Badge tone="neutral" mono>
                {user.badge_number}
              </Badge>
            )}
          </div>
          <h1 className="text-2xl font-semibold text-ivory tracking-tight">
            Welcome, {user.rank_title ? `${user.rank_title} ` : ""}
            {user.full_name}
          </h1>
          <p className="text-xs text-stone">
            Case-isolated local workstation. Every count below reflects live
            PostgreSQL/database state for your assigned investigations.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <Button
            variant="secondary"
            size="md"
            isLoading={isLoading}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={onRefresh}
          >
            Refresh
          </Button>
          {latestCase && (
            <Button
              variant="secondary"
              size="md"
              leftIcon={<ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => onNavigate("io-cases")}
            >
              Continue Investigation ({latestCase.crime_number})
            </Button>
          )}
          <Button
            variant="primary"
            size="md"
            leftIcon={<FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => onNavigate("io-create-case")}
          >
            Create New Case
          </Button>
        </div>
      </section>

      {error && (
        <AlertBanner
          tone="critical"
          title="Unable to Load Command Centre Data"
          message={error}
        />
      )}

      {/* Real Database Summary Strip */}
      <section
        aria-label="Investigation Telemetry"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Active Investigations
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-ivory">
            {data ? data.active_investigations_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Total assigned cases: {data ? data.total_cases_count : "—"}
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Pending Evidence Reviews
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-champagne">
            {data ? data.pending_evidence_reviews_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Awaiting IO confirmation or parsing
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Processing Warnings
          </p>
          <p
            className={`mt-2 text-3xl font-mono font-semibold ${
              (data?.processing_warnings_count ?? 0) > 0
                ? "text-crimson"
                : "text-ivory"
            }`}
          >
            {data ? data.processing_warnings_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Files with rejected rows or errors
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Recent Reports
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-ivory">
            {data ? data.recent_reports_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Document generation activates in M7
          </p>
        </div>
      </section>

      {/* Main Two-Column Workstation Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <Panel
            title="Recent & Active Cases"
            subtitle="Cases assigned exclusively to your account. Each case maintains isolated evidence and AI memory."
            actions={
              recentCases.length > 0 ? (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => onNavigate("io-cases")}
                >
                  View All
                </Button>
              ) : null
            }
          >
            <DataTable
              caption="Assigned cybercrime investigation cases"
              columns={caseColumns}
              rows={recentCases}
              getRowKey={(row) => row.id}
              isLoading={isLoading && !data}
              emptyState={
                <EmptyState
                  icon={<FolderOpen className="h-5 w-5" aria-hidden="true" />}
                  title="No Active Investigations Assigned"
                  description="There are currently zero cases in the database for your account. Create a new case and manually assign its local evidence folder to begin."
                  action={
                    <Button
                      variant="primary"
                      size="md"
                      leftIcon={<FilePlus2 className="h-4 w-4" aria-hidden="true" />}
                      onClick={() => onNavigate("io-create-case")}
                    >
                      Create New Case
                    </Button>
                  }
                />
              }
            />
          </Panel>

          <Panel
            title="Pending Evidence & Processing Warnings"
            subtitle="Files awaiting classification confirmation or flagged with non-silent parsing warnings."
          >
            {pendingItems.length === 0 ? (
              <EmptyState
                icon={<ShieldCheck className="h-5 w-5" aria-hidden="true" />}
                title="No Pending Evidence Reviews"
                description="All inventoried files are clear, or no case evidence folder has been scanned yet."
              />
            ) : (
              <ul className="divide-y divide-stone/15 text-xs">
                {pendingItems.map((item) => (
                  <li
                    key={item.id}
                    className="py-3 flex items-start justify-between gap-4"
                  >
                    <div>
                      <p className="font-mono text-ivory font-medium">
                        {item.original_filename}
                      </p>
                      {item.error_message && (
                        <p className="mt-1 text-crimson flex items-center gap-1.5">
                          <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          <span>{item.error_message}</span>
                        </p>
                      )}
                    </div>
                    <Badge
                      tone={
                        item.processing_status === "failed"
                          ? "critical"
                          : "warning"
                      }
                      mono
                    >
                      {item.processing_status}
                    </Badge>
                  </li>
                ))}
              </ul>
            )}
          </Panel>
        </div>

        {/* Right Rail: Recent Activity & Workstation Readiness */}
        <div className="space-y-6">
          <Panel
            title="Recent Case Activity"
            subtitle="Chronological actions recorded across your assigned cases."
          >
            {activities.length === 0 ? (
              <EmptyState
                icon={<Clock className="h-5 w-5" aria-hidden="true" />}
                title="No Case Activity Yet"
                description="Case creation, evidence folder selection, and report actions will appear here chronologically."
              />
            ) : (
              <ul className="space-y-3 text-xs">
                {activities.map((act) => (
                  <li
                    key={act.id}
                    className="border-l-2 border-champagne/60 pl-3 py-0.5 space-y-0.5"
                  >
                    <p className="font-mono text-[10px] text-champagne uppercase">
                      {act.action_type}
                    </p>
                    <p className="text-ivory">{act.summary}</p>
                    <p className="text-[11px] font-mono text-stone">
                      {new Date(act.created_at).toLocaleString()}
                    </p>
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          <Panel
            title="Local Workstation Readiness"
            subtitle="Verified infrastructure state (no cloud calls)."
          >
            <dl className="space-y-3 text-xs">
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-stone/15">
                <dt className="text-stone">Offline Enforcement</dt>
                <dd className="font-mono text-champagne">
                  {data?.system_readiness.offline_mode ? "ENABLED" : "LOCAL"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-stone/15">
                <dt className="text-stone">Database Connection</dt>
                <dd className="font-mono text-ivory">
                  {data?.system_readiness.database_status ?? "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between gap-2 pb-2 border-b border-stone/15">
                <dt className="text-stone">Local AI Model</dt>
                <dd className="font-mono text-ivory">
                  {data?.system_readiness.model_status ?? "—"}
                </dd>
              </div>
              <div className="space-y-1">
                <dt className="text-stone">Configured Model File</dt>
                <dd className="font-mono text-[11px] text-champagne break-all">
                  {data?.system_readiness.active_model_filename ?? "—"}
                </dd>
              </div>
            </dl>
          </Panel>
        </div>
      </div>
    </div>
  );
};
