import React, { useMemo } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Clock,
  FilePlus2,
  FileText,
  FolderOpen,
  GitFork,
  Network,
  RefreshCw,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import commandCentreHeroImg from "../../assets/images/command-centre-hero.jpg";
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
  onOpenGraph?: () => void;
  onOpenCase: (caseId: string) => void;
  onCreateNewCase: () => void;
  onOpenSampleCase?: () => void;
  isLoadingSampleCase?: boolean;
}

function computeCaseProgress(leadCase: CaseBrief | null, data: IOCommandCentreData | null): number {
  if (!leadCase) return 0;
  if (leadCase.status === "closed") return 100;
  let score = 25;
  if (leadCase.evidence_folder_assigned) score += 25;
  if ((data?.total_evidence_items_count ?? 0) > 0) score += 20;
  if ((data?.entities_identified_count ?? 0) > 0) score += 15;
  if (leadCase.status === "pending_review") score += 10;
  return Math.min(score, 95);
}

export const IOCommandCentre: React.FC<IOCommandCentreProps> = ({
  user,
  data,
  isLoading,
  error,
  onRefresh,
  onNavigate,
  onOpenGraph,
  onOpenCase,
  onCreateNewCase,
  onOpenSampleCase,
  isLoadingSampleCase = false,
}) => {
  const recentCases = data?.recent_cases ?? [];
  const pendingItems = data?.pending_evidence_items ?? [];
  const activities = data?.recent_activities ?? [];
  const leadCase = recentCases[0] ?? null;

  const activeCasesCount = data?.active_investigations_count ?? 0;
  const totalEvidenceCount = data?.total_evidence_items_count ?? 0;
  const entitiesCount = data?.entities_identified_count ?? 0;
  const resolvedCount = data?.resolved_cases_count ?? 0;
  const warningsCount = data?.processing_warnings_count ?? 0;
  const pendingCount = data?.pending_evidence_reviews_count ?? 0;
  const pendingVerificationsCount = data?.pending_verifications_count ?? 0;
  const totalAlertsCount = pendingCount + warningsCount + pendingVerificationsCount;

  const progressPct = useMemo(
    () => computeCaseProgress(leadCase, data),
    [leadCase, data],
  );
  const ringRadius = 42;
  const ringCircumference = 2 * Math.PI * ringRadius;
  const ringOffset = ringCircumference * (1 - progressPct / 100);

  const caseColumns: DataTableColumn<CaseBrief>[] = [
    {
      key: "crime_number",
      header: "Dossier No.",
      mono: true,
      render: (row) => (
        <div className="flex items-center gap-2 whitespace-nowrap">
          <button
            type="button"
            onClick={() => onOpenCase(row.id)}
            className="font-semibold text-forensic-cyan hover:text-white hover:underline text-left whitespace-nowrap"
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
          <p className="font-medium text-slate-100">{row.title}</p>
          <p className="text-[11px] text-slate-400">
            {row.police_station}, {row.district}
          </p>
        </div>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge
          tone={
            row.status === "closed"
              ? "accent"
              : row.status === "pending_review"
                ? "warning"
                : "ivory"
          }
          mono
        >
          {row.status.replace(/_/g, " ").toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "updated",
      header: "Updated",
      mono: true,
      render: (row) => (
        <span className="text-slate-400">
          {new Date(row.updated_at).toLocaleDateString()}
        </span>
      ),
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6 cs-fade-in">
      {/* Cinematic Investigation Command Centre Hero Banner */}
      <section className="relative overflow-hidden rounded-xl border border-slate-700/60 bg-navy-800/90 shadow-card">
        <div aria-hidden="true" className="absolute inset-0">
          <img
            src={commandCentreHeroImg}
            alt=""
            className="h-full w-full object-cover object-right opacity-55"
          />
          <div className="absolute inset-0 bg-gradient-to-r from-navy-950 via-navy-900/90 to-navy-900/35" />
        </div>

        <div className="relative z-10 p-6 sm:p-8 flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <p className="cs-eyebrow text-forensic-cyan flex items-center gap-2">
              <span className="h-1.5 w-1.5 rounded-full bg-forensic-cyan" />
              <span>Investigation Command Centre</span>
              <span aria-hidden="true">&bull;</span>
              <span>IO Command Centre</span>
            </p>
            <h1 className="text-2xl sm:text-4xl font-sans font-extrabold text-white tracking-tight">
              Digital Forensics. Done Smarter.
            </h1>
            <p className="text-xs sm:text-sm text-slate-300 leading-relaxed max-w-xl">
              Track active cybercrime dossiers, verify SHA-256 evidence, and
              uncover entity relationships. Active operator:{" "}
              <span className="font-semibold text-white">
                {user.rank_title ? `${user.rank_title} ` : ""}
                {user.full_name}
              </span>
              .
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2.5 shrink-0">
            {onOpenSampleCase && (
              <Button
                variant="secondary"
                size="sm"
                isLoading={isLoadingSampleCase}
                leftIcon={<Sparkles className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />}
                onClick={onOpenSampleCase}
              >
                Sample UPI Case
              </Button>
            )}
            <Button
              variant="secondary"
              size="sm"
              isLoading={isLoading}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={onRefresh}
            >
              Refresh
            </Button>
            <Button
              variant="primary"
              size="sm"
              leftIcon={<FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={onCreateNewCase}
            >
              New Investigation
            </Button>
          </div>
        </div>
      </section>

      {error && (
        <AlertBanner
          tone="critical"
          title="Command Centre Unavailable"
          message={error}
        />
      )}

      {/* Operational Telemetry Strip */}
      <section
        aria-label="Operational Telemetry"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <button
          type="button"
          onClick={() => onNavigate("io-cases")}
          className="text-left p-5 rounded-xl cs-glass-card hover:border-amber-400/50 transition-all group"
        >
          <div className="flex items-center justify-between">
            <div className="h-10 w-10 rounded-lg bg-amber-500/15 border border-amber-500/30 flex items-center justify-center text-amber-400">
              <FolderOpen className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="text-[11px] font-mono text-amber-300/90">
              {data?.total_cases_count ?? 0} total
            </span>
          </div>
          <p className="mt-4 text-xs font-medium text-slate-400">Active Cases</p>
          <p className="mt-1 text-3xl font-sans font-bold text-white tracking-tight">
            {activeCasesCount}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-evidence")}
          className="text-left p-5 rounded-xl cs-glass-card hover:border-forensic-blue-bright/60 transition-all group"
        >
          <div className="flex items-center justify-between">
            <div className="h-10 w-10 rounded-lg bg-forensic-blue/20 border border-forensic-blue/40 flex items-center justify-center text-forensic-blue-bright">
              <FileText className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="text-[11px] font-mono text-forensic-cyan">
              SHA-256 Sealed
            </span>
          </div>
          <p className="mt-4 text-xs font-medium text-slate-400">
            Evidence Items
          </p>
          <p className="mt-1 text-3xl font-sans font-bold text-white tracking-tight">
            {totalEvidenceCount}
          </p>
        </button>

        <button
          type="button"
          onClick={() => (onOpenGraph ? onOpenGraph() : onNavigate("io-ai-assistant"))}
          className="text-left p-5 rounded-xl cs-glass-card hover:border-forensic-cyan/60 transition-all group"
        >
          <div className="flex items-center justify-between">
            <div className="h-10 w-10 rounded-lg bg-cyan-500/15 border border-cyan-400/35 flex items-center justify-center text-forensic-cyan">
              <Network className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="text-[11px] font-mono text-forensic-cyan">
              Extracted Records
            </span>
          </div>
          <p className="mt-4 text-xs font-medium text-slate-400">
            Entities Found
          </p>
          <p className="mt-1 text-3xl font-sans font-bold text-white tracking-tight">
            {entitiesCount}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onNavigate("io-reports")}
          className="text-left p-5 rounded-xl cs-glass-card hover:border-emerald-400/50 transition-all group"
        >
          <div className="flex items-center justify-between">
            <div className="h-10 w-10 rounded-lg bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center text-emerald-400">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="text-[11px] font-mono text-emerald-300">
              {data?.recent_reports_count ?? 0} reports
            </span>
          </div>
          <p className="mt-4 text-xs font-medium text-slate-400">
            Cases Resolved
          </p>
          <p className="mt-1 text-3xl font-sans font-bold text-white tracking-tight">
            {resolvedCount}
          </p>
        </button>
      </section>

      {/* Middle Analytical & Intelligence Preview Row */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Investigation Progress Gauge Card */}
        <div className="lg:col-span-5 rounded-xl cs-glass-card p-6 flex flex-col justify-between gap-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-white">
                Investigation Progress
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Lead dossier readiness &amp; evidence ingestion
              </p>
            </div>
            {leadCase && (
              <Badge tone="warning" mono>
                {leadCase.status.replace(/_/g, " ").toUpperCase()}
              </Badge>
            )}
          </div>

          {leadCase ? (
            <div className="flex flex-col sm:flex-row lg:flex-col xl:flex-row sm:items-center lg:items-start xl:items-center gap-5">
              <div className="relative h-28 w-28 shrink-0 flex items-center justify-center">
                <svg
                  viewBox="0 0 100 100"
                  className="h-full w-full -rotate-90"
                  aria-label={`Investigation progress ${progressPct}%`}
                >
                  <circle
                    cx="50"
                    cy="50"
                    r={ringRadius}
                    fill="none"
                    stroke="rgba(148, 163, 184, 0.16)"
                    strokeWidth="9"
                  />
                  <circle
                    cx="50"
                    cy="50"
                    r={ringRadius}
                    fill="none"
                    stroke="url(#csProgressGrad)"
                    strokeWidth="9"
                    strokeLinecap="round"
                    strokeDasharray={ringCircumference}
                    strokeDashoffset={ringOffset}
                  />
                  <defs>
                    <linearGradient
                      id="csProgressGrad"
                      x1="0%"
                      y1="0%"
                      x2="100%"
                      y2="0%"
                    >
                      <stop offset="0%" stopColor="#F59E0B" />
                      <stop offset="100%" stopColor="#22D3EE" />
                    </linearGradient>
                  </defs>
                </svg>
                <span className="absolute text-2xl font-sans font-bold text-white">
                  {progressPct}%
                </span>
              </div>

              <div className="min-w-0 space-y-2 flex-1 w-full">
                <p className="text-sm font-semibold text-white line-clamp-2" title={leadCase.title}>
                  {leadCase.title}
                </p>
                <p className="text-xs font-mono text-forensic-cyan break-all">
                  {leadCase.crime_number}
                </p>
                <p className="text-[11px] text-slate-400">
                  Last updated:{" "}
                  {new Date(leadCase.updated_at).toLocaleString()}
                </p>
                <Button
                  variant="primary"
                  size="sm"
                  onClick={() => onOpenCase(leadCase.id)}
                  rightIcon={<ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
                  className="mt-1 bg-amber-500 hover:bg-amber-400 text-navy-950 border-amber-400 font-semibold"
                >
                  View Case
                </Button>
              </div>
            </div>
          ) : (
            <EmptyState
              icon={<FolderOpen className="h-5 w-5" />}
              title="No Active Investigations Assigned"
              description="Create a new investigation or launch the synthetic UPI fraud demo case to begin."
              action={
                onOpenSampleCase ? (
                  <Button
                    variant="primary"
                    size="sm"
                    onClick={onOpenSampleCase}
                    isLoading={isLoadingSampleCase}
                  >
                    Open Sample UPI Fraud Case
                  </Button>
                ) : undefined
              }
            />
          )}
        </div>

        {/* Relationship Intelligence Preview Card */}
        <div className="lg:col-span-7 rounded-xl cs-glass-card p-6 relative overflow-hidden flex flex-col justify-between">
          <div className="relative z-10 flex items-start justify-between gap-4">
            <div>
              <h2 className="text-base font-semibold text-white">
                Relationship Intelligence
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                Interactive link analysis across victims, suspects, UPI IDs,
                devices &amp; IPs
              </p>
            </div>
            <Badge tone="accent" mono>
              {entitiesCount} ENTITIES
            </Badge>
          </div>

          {/* Interactive Cyber-Constellation Preview Graphic */}
          <div className="relative my-4 h-36 rounded-lg bg-navy-950/75 border border-slate-800/80 overflow-hidden flex items-center justify-center">
            <svg
              viewBox="0 0 560 160"
              className="w-full h-full opacity-90"
              aria-hidden="true"
            >
              <g stroke="rgba(34,211,238,0.28)" strokeWidth="1.2">
                <line x1="90" y1="80" x2="210" y2="45" />
                <line x1="90" y1="80" x2="210" y2="115" />
                <line x1="210" y1="45" x2="330" y2="80" />
                <line x1="210" y1="115" x2="330" y2="80" />
                <line x1="330" y1="80" x2="455" y2="42" />
                <line x1="330" y1="80" x2="465" y2="118" />
                <line x1="210" y1="45" x2="355" y2="25" />
              </g>
              <circle cx="90" cy="80" r="7" fill="#3B82F6" />
              <circle cx="210" cy="45" r="6" fill="#22D3EE" />
              <circle cx="210" cy="115" r="6" fill="#A855F7" />
              <circle cx="330" cy="80" r="10" fill="#EF4444" stroke="#FCA5A5" strokeWidth="2" />
              <circle cx="455" cy="42" r="7" fill="#F59E0B" />
              <circle cx="465" cy="118" r="6" fill="#10B981" />
              <circle cx="355" cy="25" r="5" fill="#22D3EE" />
            </svg>
            <div className="absolute bottom-3 left-4 flex items-center gap-3 text-[11px] font-mono text-slate-300">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-red-500" /> Suspect
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-forensic-blue-bright" />{" "}
                Victim
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-amber-400" /> Account
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2 w-2 rounded-full bg-forensic-cyan" /> IP /
                Device
              </span>
            </div>
            <div className="absolute bottom-3 right-3">
              <Button
                variant="primary"
                size="sm"
                onClick={() =>
                  onOpenGraph ? onOpenGraph() : onNavigate("io-ai-assistant")
                }
                leftIcon={<GitFork className="h-3.5 w-3.5" aria-hidden="true" />}
                rightIcon={<ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />}
              >
                Explore Graph
              </Button>
            </div>
          </div>
        </div>
      </section>

      {/* Bottom Activity & Alerts Row */}
      <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Recent Investigation Activity */}
        <div className="lg:col-span-7 rounded-xl cs-glass-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">
              Recent Activity
            </h2>
            <span className="text-[11px] font-mono text-slate-400">
              AUDIT TRAIL
            </span>
          </div>

          {activities.length === 0 ? (
            <EmptyState
              icon={<Clock className="h-5 w-5" />}
              title="No Recent Activity"
              description="Case creation, evidence ingestion, and verification events will appear here."
            />
          ) : (
            <ul className="divide-y divide-slate-800/80">
              {activities.slice(0, 5).map((act) => (
                <li
                  key={act.id}
                  className="py-3 flex items-start justify-between gap-4"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <span className="mt-0.5 h-6 w-6 rounded-full bg-forensic-blue/15 border border-forensic-cyan/30 flex items-center justify-center text-forensic-cyan shrink-0">
                      <Clock className="h-3.5 w-3.5" aria-hidden="true" />
                    </span>
                    <div className="min-w-0">
                      <p className="text-xs font-medium text-slate-100 truncate">
                        {act.summary}
                      </p>
                      <p className="text-[10.5px] font-mono text-slate-500 mt-0.5 uppercase">
                        {act.action_type.replace(/_/g, " ")}
                      </p>
                    </div>
                  </div>
                  <span className="text-[11px] font-mono text-slate-400 shrink-0">
                    {new Date(act.created_at).toLocaleTimeString([], {
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>

        {/* Pending Officer Verification Alerts */}
        <div className="lg:col-span-5 rounded-xl cs-glass-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">Alerts</h2>
            <button
              type="button"
              onClick={() => onNavigate("io-evidence")}
              className="text-xs font-medium text-forensic-cyan hover:underline inline-flex items-center gap-1"
            >
              View All <ArrowRight className="h-3 w-3" aria-hidden="true" />
            </button>
          </div>

          <div
            className={`p-4 rounded-lg border ${
              totalAlertsCount > 0
                ? "bg-red-950/35 border-red-500/40"
                : "bg-navy-900/60 border-slate-700/60"
            }`}
          >
            <div className="flex items-start gap-3">
              <div
                className={`h-9 w-9 rounded-lg flex items-center justify-center shrink-0 ${
                  totalAlertsCount > 0
                    ? "bg-red-500/20 text-red-400"
                    : "bg-emerald-500/15 text-emerald-400"
                }`}
              >
                {totalAlertsCount > 0 ? (
                  <AlertTriangle className="h-5 w-5" aria-hidden="true" />
                ) : (
                  <ShieldAlert className="h-5 w-5" aria-hidden="true" />
                )}
              </div>
              <div className="space-y-1">
                <p className="text-sm font-semibold text-white">
                  {totalAlertsCount > 0
                    ? `${totalAlertsCount} pending findings`
                    : "All findings verified"}
                </p>
                <p className="text-xs text-slate-400">
                  {totalAlertsCount > 0
                    ? `${pendingCount} evidence reviews, ${warningsCount} warnings, ${pendingVerificationsCount} finding verifications require officer review.`
                    : "No unverified evidence items or processing warnings in your assigned cases."}
                </p>
              </div>
            </div>
          </div>

          {pendingItems.length > 0 && (
            <ul className="space-y-2">
              {pendingItems.slice(0, 3).map((ev) => (
                <li
                  key={ev.id}
                  className="flex items-center justify-between gap-2 px-3 py-2 rounded-md bg-navy-900/70 border border-slate-800 text-xs"
                >
                  <span className="truncate text-slate-200 font-mono">
                    {ev.original_filename}
                  </span>
                  <Badge tone="warning" mono>
                    {ev.processing_status}
                  </Badge>
                </li>
              ))}
            </ul>
          )}
        </div>
      </section>

      {/* Active Case Dossiers Table */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-white">
              Assigned Case Dossiers
            </h2>
            <p className="text-xs text-slate-400">
              Select a dossier to inspect evidence, relationship graph, or
              generate reports
            </p>
          </div>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => onNavigate("io-cases")}
          >
            All Cases
          </Button>
        </div>

        <DataTable
          caption="Recent Investigating Officer Cases"
          columns={caseColumns}
          rows={recentCases}
          getRowKey={(r) => r.id}
          isLoading={isLoading}
          emptyState={
            <EmptyState
              icon={<FolderOpen className="h-5 w-5" />}
              title="No Assigned Cases Yet"
              description="Create your first cybercrime investigation dossier or open the synthetic UPI fraud demo."
              action={
                <Button variant="primary" size="sm" onClick={onCreateNewCase}>
                  Create Investigation
                </Button>
              }
            />
          }
        />
      </section>
    </div>
  );
};
