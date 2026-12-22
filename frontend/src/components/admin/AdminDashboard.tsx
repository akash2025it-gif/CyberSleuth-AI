import React from "react";
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  RefreshCw,
  ScrollText,
  Settings,
  Shield,
  UserCheck,
  Users,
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
  AdminDashboardData,
  AdminUserRow,
  UserSummary,
} from "../../types/auth";
import type { AppRouteKey } from "../layout/WorkstationShell";

interface AdminDashboardProps {
  user: UserSummary;
  data: AdminDashboardData | null;
  isLoading: boolean;
  error: string | null;
  onRefresh: () => void;
  onNavigate: (route: AppRouteKey) => void;
}

export const AdminDashboard: React.FC<AdminDashboardProps> = ({
  user,
  data,
  isLoading,
  error,
  onRefresh,
  onNavigate,
}) => {
  const userRows = data?.recent_users ?? [];
  const activeUsersTotal =
    (data?.active_officers_count ?? 0) + (data?.active_admins_count ?? 0);

  const userColumns: DataTableColumn<AdminUserRow>[] = [
    {
      key: "name",
      header: "Name",
      render: (row) => (
        <div>
          <p className="font-semibold text-white">{row.full_name}</p>
          <p className="font-mono text-[11px] text-slate-400">
            @{row.username}
          </p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (row) => (
        <span className="text-slate-200">
          {row.role === "administrator"
            ? "Administrator"
            : "Investigating Officer"}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={row.is_active ? "accent" : "critical"} mono>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  const isHealthy = data?.system_readiness.database_status === "connected";

  return (
    <div className="max-w-7xl mx-auto space-y-6 cs-fade-in">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="cs-eyebrow text-forensic-cyan">
            Police Cyber Governance &bull; Security Operations
          </p>
          <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white tracking-tight mt-1">
            Administrator Dashboard
          </h1>
          <p className="text-xs sm:text-sm text-slate-400 mt-1">
            System overview and management &bull; Signed in as{" "}
            <span className="font-medium text-white">{user.full_name}</span>
          </p>
        </div>

        <div className="flex items-center gap-2.5">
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
            leftIcon={<Users className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => onNavigate("admin-users")}
          >
            Manage Users
          </Button>
        </div>
      </div>

      {error && (
        <AlertBanner
          tone="critical"
          title="Unable to Load Administrator Dashboard"
          message={error}
        />
      )}

      {/* 4 Telemetry Cards */}
      <section
        aria-label="Administrator Metrics"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <div className="cs-glass-card rounded-xl p-5 flex items-center gap-4">
          <div className="h-11 w-11 rounded-lg bg-forensic-blue/20 border border-forensic-blue/40 flex items-center justify-center text-forensic-blue-bright shrink-0">
            <Users className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Total Users</p>
            <p className="text-2xl font-bold font-mono text-white mt-0.5">
              {data ? data.total_users_count : "—"}
            </p>
          </div>
        </div>

        <div className="cs-glass-card rounded-xl p-5 flex items-center gap-4">
          <div className="h-11 w-11 rounded-lg bg-cyan-500/15 border border-cyan-400/35 flex items-center justify-center text-forensic-cyan shrink-0">
            <UserCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Active Users</p>
            <p className="text-2xl font-bold font-mono text-white mt-0.5">
              {data ? activeUsersTotal : "—"}
            </p>
          </div>
        </div>

        <div className="cs-glass-card rounded-xl p-5 flex items-center gap-4">
          <div className="h-11 w-11 rounded-lg bg-amber-500/15 border border-amber-500/35 flex items-center justify-center text-amber-400 shrink-0">
            <ScrollText className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">Audit Events</p>
            <p className="text-2xl font-bold font-mono text-white mt-0.5">
              {data ? data.audit_events_count : "—"}
            </p>
          </div>
        </div>

        <div className="cs-glass-card rounded-xl p-5 flex items-center gap-4">
          <div className="h-11 w-11 rounded-lg bg-emerald-500/15 border border-emerald-500/35 flex items-center justify-center text-emerald-400 shrink-0">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-slate-400 font-medium">System Health</p>
            <p className="text-xl font-bold text-white mt-0.5">
              {data ? (isHealthy ? "Healthy" : "Degraded") : "—"}
            </p>
          </div>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 cs-glass-card rounded-xl overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
            <h2 className="text-base font-semibold text-white">
              User Management
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("admin-users")}
              className="inline-flex items-center gap-1 text-xs font-medium text-forensic-cyan hover:underline"
            >
              <span>View All</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>

          <div className="p-4">
            <DataTable
              caption="Registered workstation accounts"
              columns={userColumns}
              rows={userRows}
              getRowKey={(row) => row.id}
              isLoading={isLoading && !data}
              emptyState={
                <EmptyState
                  title="No Accounts Found"
                  description="Provision Investigating Officer or Administrator accounts."
                />
              }
            />
          </div>
        </section>

        <div className="space-y-6">
          <section className="cs-glass-card rounded-xl p-5 space-y-3">
            <h2 className="text-base font-semibold text-white">
              System Information
            </h2>
            <dl className="divide-y divide-slate-800 text-xs">
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-slate-400">Model</dt>
                <dd className="font-mono font-medium text-forensic-cyan truncate max-w-[190px]">
                  {data?.system_readiness.active_model_filename ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-slate-400">Model Weights</dt>
                <dd className="font-mono font-medium text-amber-300">
                  {data?.system_readiness.model_status ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-slate-400">Database</dt>
                <dd className="font-mono font-medium text-emerald-400">
                  {data?.system_readiness.database_status ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-slate-400">Inactivity Lock</dt>
                <dd className="font-mono font-medium text-white">
                  {data?.system_readiness.inactivity_timeout_minutes ?? 30} min
                </dd>
              </div>
            </dl>
          </section>

          <section className="cs-glass-card rounded-xl p-5 space-y-2.5">
            <h2 className="text-sm font-semibold text-white">
              Governance Controls
            </h2>
            <Button
              variant="secondary"
              size="md"
              className="w-full justify-start"
              leftIcon={<ScrollText className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />}
              onClick={() => onNavigate("admin-audit")}
            >
              Inspect Append-Only Audit Logs
            </Button>
            <Button
              variant="secondary"
              size="md"
              className="w-full justify-start"
              leftIcon={<Shield className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />}
              onClick={() => onNavigate("admin-anonymisation")}
            >
              Data Anonymisation Entry
            </Button>
            <Button
              variant="secondary"
              size="md"
              className="w-full justify-start"
              leftIcon={<Bot className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />}
              onClick={() => onNavigate("admin-models")}
            >
              Local AI Model Status
            </Button>
            <Button
              variant="secondary"
              size="md"
              className="w-full justify-start"
              leftIcon={<Settings className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />}
              onClick={() => onNavigate("admin-config")}
            >
              System Configuration
            </Button>
          </section>
        </div>
      </div>
    </div>
  );
};
