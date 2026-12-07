import React, { useCallback, useEffect, useState } from "react";
import { RefreshCw } from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Panel,
  type DataTableColumn,
} from "../ui";
import { fetchAdminAuditLogs } from "../../lib/api";
import type { AuditLogEntryRow } from "../../types/auth";

interface AuditLogViewProps {
  token: string;
}

export const AuditLogView: React.FC<AuditLogViewProps> = ({ token }) => {
  const [logs, setLogs] = useState<AuditLogEntryRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadLogs = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const rows = await fetchAdminAuditLogs(token, 100);
      setLogs(rows);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load audit logs.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const columns: DataTableColumn<AuditLogEntryRow>[] = [
    {
      key: "seq",
      header: "Seq",
      mono: true,
      render: (row) => `#${row.sequence_no}`,
    },
    {
      key: "timestamp",
      header: "Timestamp",
      mono: true,
      render: (row) => new Date(row.created_at).toLocaleString(),
    },
    {
      key: "actor",
      header: "Actor",
      mono: true,
      render: (row) => `${row.actor_username} (${row.actor_role})`,
    },
    {
      key: "action",
      header: "Action",
      mono: true,
      render: (row) => row.action,
    },
    {
      key: "resource",
      header: "Resource",
      mono: true,
      render: (row) =>
        row.resource_id
          ? `${row.resource_type}:${row.resource_id.slice(0, 8)}`
          : row.resource_type,
    },
    {
      key: "outcome",
      header: "Outcome",
      render: (row) => (
        <Badge tone={row.outcome === "success" ? "ivory" : "critical"} mono>
          {row.outcome.toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "hash",
      header: "SHA-256 Chain",
      mono: true,
      render: (row) => `${row.entry_hash.slice(0, 16)}…`,
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-serif font-semibold text-obsidian">
            Append-Only Audit Log Viewer
          </h1>
          <p className="text-sm text-obsidian/70 mt-1">
            Immutable, SHA-256 hash-chained workstation activity ledger. CSV/JSON
            signed audit export activates in Milestone 7.
          </p>
        </div>
        <Button
          variant="ivory"
          size="sm"
          isLoading={isLoading}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => void loadLogs()}
        >
          Refresh Ledger
        </Button>
      </div>

      {error && (
        <AlertBanner tone="critical" title="Audit Error" message={error} />
      )}

      <Panel
        surface="ivory"
        title="Recorded Audit Chain"
        subtitle="Newest entries appear first; database triggers block UPDATE and DELETE operations on PostgreSQL."
      >
        <DataTable
          caption="Append-only audit logs"
          columns={columns}
          rows={logs}
          getRowKey={(row) => row.id}
          isLoading={isLoading && logs.length === 0}
          emptyState={
            <EmptyState
              title="No Audit Events"
              description="Workstation events will appear here automatically."
            />
          }
        />
      </Panel>
    </div>
  );
};
