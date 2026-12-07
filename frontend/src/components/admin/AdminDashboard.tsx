import React from "react";
import {
  Bot,
  RefreshCw,
  ScrollText,
  Settings,
  Shield,
  Users,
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
  AdminDashboardData,
  AuditLogEntryRow,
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
  const auditRows = data?.recent_audit_logs ?? [];

  const auditColumns: DataTableColumn<AuditLogEntryRow>[] = [
    {
      key: "seq",
      header: "#",
      mono: true,
      render: (row) => `#${row.sequence_no}`,
    },
    {
      key: "actor",
      header: "Actor",
      mono: true,
      render: (row) => (
        <div>
          <span className="font-semibold">{row.actor_username}</span>
          <span className="block text-[10px] text-obsidian/65">
            {row.actor_role}
          </span>
        </div>
      ),
    },
    {
      key: "action",
      header: "Action",
      mono: true,
      render: (row) => row.action,
    },
    {
      key: "outcome",
      header: "Outcome",
      render: (row) => (
        <Badge
          tone={row.outcome === "success" ? "ivory" : "critical"}
          mono
        >
          {row.outcome.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "hash",
      header: "Entry Hash",
      mono: true,
      render: (row) => `${row.entry_hash.slice(0, 14)}…`,
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <section className="bg-graphite border border-stone/20 rounded-sm p-6 flex flex-wrap items-center justify-between gap-4">
        <div className="space-y-1.5 max-w-2xl">
          <div className="flex items-center gap-2">
            <Badge tone="accent" mono>
              POLICE ADMINISTRATOR CONSOLE
            </Badge>
            <Badge tone="neutral" mono>
              RBAC ISOLATED
            </Badge>
          </div>
          <h1 className="text-2xl font-semibold text-ivory tracking-tight">
            System Governance &amp; Security Overview
          </h1>
          <p className="text-xs text-stone">
            Signed in as <span className="text-ivory">{user.full_name}</span>.
            Administrators manage accounts, audit logs, anonymisation, and local
            AI models, and are restricted from accessing case evidence or IO chat.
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
          <Button
            variant="primary"
            size="md"
            leftIcon={<Users className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => onNavigate("admin-users")}
          >
            Manage Users
          </Button>
        </div>
      </section>

      {error && (
        <AlertBanner
          tone="critical"
          title="Unable to Load Administrator Dashboard"
          message={error}
        />
      )}

      {/* Real Database Counts */}
      <section
        aria-label="Administrator Metrics"
        className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4"
      >
        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Total Accounts
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-ivory">
            {data ? data.total_users_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Inactive accounts: {data ? data.inactive_users_count : "—"}
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Active Officers
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-champagne">
            {data ? data.active_officers_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Investigating Officer role
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Active Administrators
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-ivory">
            {data ? data.active_admins_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            Governance &amp; audit privileges
          </p>
        </div>

        <div className="bg-graphite border border-stone/20 rounded-sm p-4">
          <p className="text-[11px] font-mono uppercase tracking-wider text-stone">
            Append-Only Audit Events
          </p>
          <p className="mt-2 text-3xl font-mono font-semibold text-ivory">
            {data ? data.audit_events_count : "—"}
          </p>
          <p className="mt-1 text-[11px] text-stone">
            SHA-256 chained ledger records
          </p>
        </div>
      </section>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2">
          <Panel
            title="Recent Audit Trail Overview"
            subtitle="Tamper-evident hash-chained events recorded by the backend."
            actions={
              <Button
                variant="ghost"
                size="sm"
                leftIcon={<ScrollText className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => onNavigate("admin-audit")}
              >
                Full Audit Log
              </Button>
            }
          >
            <DataTable
              caption="Recent append-only audit log entries"
              columns={auditColumns}
              rows={auditRows}
              getRowKey={(row) => row.id}
              isLoading={isLoading && !data}
              emptyState={
                <EmptyState
                  title="No Audit Entries Recorded"
                  description="Authentication, user provisioning, and RBAC events will appear here."
                />
              }
            />
          </Panel>
        </div>

        <div className="space-y-6">
          <Panel
            title="System Health & Local Model"
            subtitle="Authoritative workstation status."
          >
            <dl className="space-y-3 text-xs">
              <div className="flex items-center justify-between pb-2 border-b border-stone/15">
                <dt className="text-stone">Database Status</dt>
                <dd className="font-mono text-ivory">
                  {data?.system_readiness.database_status ?? "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between pb-2 border-b border-stone/15">
                <dt className="text-stone">Offline Mode</dt>
                <dd className="font-mono text-champagne">
                  {data?.system_readiness.offline_mode ? "ENFORCED" : "LOCAL"}
                </dd>
              </div>
              <div className="flex items-center justify-between pb-2 border-b border-stone/15">
                <dt className="text-stone">Local AI Weights</dt>
                <dd className="font-mono text-ivory">
                  {data?.system_readiness.model_status ?? "—"}
                </dd>
              </div>
              <div className="flex items-center justify-between pb-2 border-b border-stone/15">
                <dt className="text-stone">Session Lock Policy</dt>
                <dd className="font-mono text-ivory">
                  {data?.system_readiness.inactivity_timeout_minutes ?? 30} min
                </dd>
              </div>
              <div className="space-y-1">
                <dt className="text-stone">Active Model Filename</dt>
                <dd className="font-mono text-[11px] text-champagne break-all">
                  {data?.system_readiness.active_model_filename ?? "—"}
                </dd>
              </div>
            </dl>
          </Panel>

          <Panel
            title="Administrative Entry Points"
            subtitle="Direct navigation to governance modules."
          >
            <div className="space-y-2">
              <Button
                variant="secondary"
                size="md"
                className="w-full justify-start"
                leftIcon={<Shield className="h-4 w-4 text-champagne" aria-hidden="true" />}
                onClick={() => onNavigate("admin-anonymisation")}
              >
                Data Anonymisation Console
              </Button>
              <Button
                variant="secondary"
                size="md"
                className="w-full justify-start"
                leftIcon={<Bot className="h-4 w-4 text-champagne" aria-hidden="true" />}
                onClick={() => onNavigate("admin-models")}
              >
                Local AI Model Management
              </Button>
              <Button
                variant="secondary"
                size="md"
                className="w-full justify-start"
                leftIcon={<Settings className="h-4 w-4 text-champagne" aria-hidden="true" />}
                onClick={() => onNavigate("admin-config")}
              >
                System Configuration &amp; Health
              </Button>
            </div>
          </Panel>
        </div>
      </div>
    </div>
  );
};
