import React, { useCallback, useEffect, useState } from "react";
import { Download, RefreshCw, ShieldCheck } from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Panel,
  type DataTableColumn,
} from "../ui";
import {
  exportAdminAuditLogsApi,
  fetchAdminAuditLogs,
  verifyAdminAuditChainApi,
} from "../../lib/api";
import type {
  AuditChainVerificationResponse,
  AuditLogEntryRow,
} from "../../types/auth";

interface AuditLogViewProps {
  token: string;
}

export const AuditLogView: React.FC<AuditLogViewProps> = ({ token }) => {
  const [logs, setLogs] = useState<AuditLogEntryRow[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [isVerifying, setIsVerifying] = useState(false);
  const [isExporting, setIsExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [verification, setVerification] =
    useState<AuditChainVerificationResponse | null>(null);
  const [exportNotice, setExportNotice] = useState<string | null>(null);

  const [actionFilter, setActionFilter] = useState("");
  const [actorFilter, setActorFilter] = useState("");
  const [outcomeFilter, setOutcomeFilter] = useState("");

  const loadLogs = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const rows = await fetchAdminAuditLogs(token, 100, {
        action: actionFilter.trim() || undefined,
        actor_username: actorFilter.trim() || undefined,
        outcome: outcomeFilter.trim() || undefined,
      });
      setLogs(rows);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load audit logs.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [actionFilter, actorFilter, outcomeFilter, token]);

  useEffect(() => {
    void loadLogs();
  }, [loadLogs]);

  const handleVerifyChain = async () => {
    setIsVerifying(true);
    setError(null);
    try {
      const res = await verifyAdminAuditChainApi(token);
      setVerification(res);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Audit chain verification failed.",
      );
    } finally {
      setIsVerifying(false);
    }
  };

  const handleExport = async (format: "csv" | "json") => {
    setIsExporting(true);
    setError(null);
    setExportNotice(null);
    try {
      const res = await exportAdminAuditLogsApi(token, {
        export_format: format,
        action: actionFilter.trim() || undefined,
        actor_username: actorFilter.trim() || undefined,
        outcome: outcomeFilter.trim() || undefined,
      });
      const blob = new Blob([res.content], {
        type: format === "csv" ? "text/csv;charset=utf-8" : "application/json;charset=utf-8",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = res.filename;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setExportNotice(
        `Exported ${res.record_count} entries to ${res.filename} · SHA-256 ${res.export_sha256.slice(0, 14)}…`,
      );
      await loadLogs();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Audit export failed.");
    } finally {
      setIsExporting(false);
    }
  };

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
          <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white">
            Append-Only Audit Log Viewer
          </h1>
          <p className="text-sm text-slate-400 mt-1">
            Immutable, SHA-256 hash-chained workstation activity ledger with integrity verification and signed CSV/JSON export.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="ivory"
            size="sm"
            isLoading={isVerifying}
            leftIcon={<ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void handleVerifyChain()}
          >
            Verify Hash Chain
          </Button>
          <Button
            variant="ivory"
            size="sm"
            isLoading={isExporting}
            leftIcon={<Download className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void handleExport("csv")}
          >
            Export CSV
          </Button>
          <Button
            variant="ivory"
            size="sm"
            isLoading={isExporting}
            leftIcon={<Download className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => void handleExport("json")}
          >
            Export JSON
          </Button>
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
      </div>

      {error && (
        <AlertBanner tone="critical" title="Audit Error" message={error} />
      )}
      {verification && (
        <AlertBanner
          tone={verification.chain_valid ? "warning" : "critical"}
          title={verification.chain_valid ? "Audit Chain Verified" : "Audit Chain Integrity Alert"}
          message={verification.reason}
        />
      )}
      {exportNotice && (
        <AlertBanner tone="warning" title="Audit Export Complete" message={exportNotice} />
      )}

      <Panel
        surface="ivory"
        title="Filter Ledger"
        subtitle="Filter immutable entries by action, actor username, or outcome before viewing or exporting."
      >
        <div className="grid grid-cols-1 md:grid-cols-4 gap-3 text-xs">
          <input
            type="text"
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            placeholder="Filter action (e.g. DOCUMENT_GENERATED)"
            className="h-9 px-3 bg-navy-950 text-white border border-slate-700 rounded-md placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
          />
          <input
            type="text"
            value={actorFilter}
            onChange={(e) => setActorFilter(e.target.value)}
            placeholder="Filter actor username"
            className="h-9 px-3 bg-navy-950 text-white border border-slate-700 rounded-md placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
          />
          <select
            aria-label="Outcome Filter"
            value={outcomeFilter}
            onChange={(e) => setOutcomeFilter(e.target.value)}
            className="h-9 px-3 bg-navy-950 text-white border border-slate-700 rounded-md placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
          >
            <option value="">All Outcomes</option>
            <option value="success">Success</option>
            <option value="warning">Warning</option>
            <option value="refused">Refused</option>
            <option value="blocked">Blocked</option>
            <option value="failure">Failure</option>
          </select>
          <Button variant="primary" size="sm" onClick={() => void loadLogs()}>
            Apply Filters
          </Button>
        </div>
      </Panel>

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
