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
          <p className="font-semibold text-obsidian">{row.full_name}</p>
          <p className="font-mono text-[11px] text-obsidian/65">
            @{row.username}
          </p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (row) =>
        row.role === "administrator"
          ? "Administrator"
          : "Investigating Officer",
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={row.is_active ? "ivory" : "critical"} mono>
          {row.is_active ? "Active" : "Inactive"}
        </Badge>
      ),
    },
  ];

  const isHealthy = data?.system_readiness.database_status === "connected";

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      {/* Header matching approved Administrator Dashboard mockup */}
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-sans font-bold text-obsidian tracking-tight">
            Administrator Dashboard
          </h1>
          <p className="text-sm text-obsidian/70 mt-1">
            System overview and management &bull; Signed in as{" "}
            <span className="font-medium text-obsidian">{user.full_name}</span>
          </p>
        </div>

        <div className="flex items-center gap-2.5">
          <Button
            variant="ivory"
            size="sm"
            isLoading={isLoading}
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={onRefresh}
          >
            Refresh
          </Button>
          <Button
            variant="danger"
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

      {/* 4 KPI Metric Cards */}
      <section
        aria-label="Administrator Metrics"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <div className="bg-white/90 border border-stone/40 rounded-lg p-5 flex items-center gap-4 shadow-[0_2px_10px_rgba(23,23,23,0.05)]">
          <div className="h-11 w-11 rounded-full bg-ivory border border-stone/40 flex items-center justify-center text-obsidian shrink-0">
            <Users className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-obsidian/70 font-medium">Total Users</p>
            <p className="text-2xl font-semibold font-mono text-obsidian mt-0.5">
              {data ? data.total_users_count : "—"}
            </p>
          </div>
        </div>

        <div className="bg-white/85 border border-stone/35 rounded-sm p-5 flex items-center gap-4 shadow-sm">
          <div className="h-11 w-11 rounded-full bg-ivory border border-champagne/60 flex items-center justify-center text-champagne shrink-0">
            <UserCheck className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-obsidian/70 font-medium">Active Users</p>
            <p className="text-2xl font-semibold font-mono text-obsidian mt-0.5">
              {data ? activeUsersTotal : "—"}
            </p>
          </div>
        </div>

        <div className="bg-white/85 border border-stone/35 rounded-sm p-5 flex items-center gap-4 shadow-sm">
          <div className="h-11 w-11 rounded-full bg-ivory border border-champagne/60 flex items-center justify-center text-champagne shrink-0">
            <ScrollText className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-obsidian/70 font-medium">Audit Events</p>
            <p className="text-2xl font-semibold font-mono text-obsidian mt-0.5">
              {data ? data.audit_events_count : "—"}
            </p>
          </div>
        </div>

        <div className="bg-white/85 border border-stone/35 rounded-sm p-5 flex items-center gap-4 shadow-sm">
          <div className="h-11 w-11 rounded-full bg-ivory border border-champagne/60 flex items-center justify-center text-champagne shrink-0">
            <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
          </div>
          <div>
            <p className="text-xs text-obsidian/70 font-medium">System Health</p>
            <p className="text-xl font-semibold text-obsidian mt-0.5">
              {data ? (isHealthy ? "Healthy" : "Degraded") : "—"}
            </p>
          </div>
        </div>
      </section>

      {/* Main 2-Column Content: User Management + System Information */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <section className="lg:col-span-2 bg-white/85 border border-stone/35 rounded-sm shadow-sm overflow-hidden">
          <div className="px-5 py-4 border-b border-stone/25 flex items-center justify-between">
            <h2 className="text-base font-semibold text-obsidian">
              User Management
            </h2>
            <button
              type="button"
              onClick={() => onNavigate("admin-users")}
              className="inline-flex items-center gap-1 text-xs font-medium text-obsidian/75 hover:text-obsidian"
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
          <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm space-y-3">
            <h2 className="text-base font-semibold text-obsidian">
              System Information
            </h2>
            <dl className="divide-y divide-stone/20 text-xs">
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-obsidian/70">Model</dt>
                <dd className="font-mono font-medium text-obsidian truncate max-w-[190px]">
                  {data?.system_readiness.active_model_filename ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-obsidian/70">Model Weights</dt>
                <dd className="font-mono font-medium text-obsidian">
                  {data?.system_readiness.model_status ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-obsidian/70">Database</dt>
                <dd className="font-mono font-medium text-obsidian">
                  {data?.system_readiness.database_status ?? "—"}
                </dd>
              </div>
              <div className="py-2.5 flex items-center justify-between gap-2">
                <dt className="text-obsidian/70">Inactivity Lock</dt>
                <dd className="font-mono font-medium text-obsidian">
                  {data?.system_readiness.inactivity_timeout_minutes ?? 30} min
                </dd>
              </div>
            </dl>
          </section>

          <section className="bg-white/85 border border-stone/35 rounded-sm p-5 shadow-sm space-y-2.5">
            <h2 className="text-sm font-semibold text-obsidian">
              Governance Controls
            </h2>
            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<ScrollText className="h-4 w-4 text-crimson" aria-hidden="true" />}
              onClick={() => onNavigate("admin-audit")}
            >
              Inspect Append-Only Audit Logs
            </Button>
            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<Shield className="h-4 w-4 text-crimson" aria-hidden="true" />}
              onClick={() => onNavigate("admin-anonymisation")}
            >
              Data Anonymisation Entry
            </Button>
            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<Bot className="h-4 w-4 text-crimson" aria-hidden="true" />}
              onClick={() => onNavigate("admin-models")}
            >
              Local AI Model Status
            </Button>
            <Button
              variant="ivory"
              size="md"
              className="w-full justify-start"
              leftIcon={<Settings className="h-4 w-4 text-crimson" aria-hidden="true" />}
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
