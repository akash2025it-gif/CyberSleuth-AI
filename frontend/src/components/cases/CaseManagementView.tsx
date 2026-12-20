import React, { useCallback, useEffect, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  FolderInput,
  FolderOpen,
  MoreHorizontal,
  Plus,
  Search,
  X,
} from "lucide-react";
import {
  AlertBanner,
  Badge,
  Button,
  DataTable,
  EmptyState,
  Input,
  type DataTableColumn,
} from "../ui";
import { createCaseApi, fetchCases } from "../../lib/api";
import type { CaseListItem } from "../../types/auth";

interface CaseManagementViewProps {
  token: string;
  openCreateModalInitially?: boolean;
  onConsumeCreateFlag?: () => void;
  onSelectCase: (caseId: string) => void;
  onAssignFolder: (caseId: string) => void;
  onOpenSampleCase?: () => void;
  isLoadingSampleCase?: boolean;
}

function statusBadgeTone(
  status: string,
): "ivory" | "accent" | "warning" | "critical" {
  switch (status) {
    case "in_progress":
    case "reopened":
      return "accent";
    case "pending_review":
      return "warning";
    case "closed":
      return "ivory";
    default:
      return "ivory";
  }
}

export const CaseManagementView: React.FC<CaseManagementViewProps> = ({
  token,
  openCreateModalInitially = false,
  onConsumeCreateFlag,
  onSelectCase,
  onAssignFolder,
  onOpenSampleCase,
  isLoadingSampleCase = false,
}) => {
  const [items, setItems] = useState<CaseListItem[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [openMenuCaseId, setOpenMenuCaseId] = useState<string | null>(null);

  // Create Case Modal state
  const [showCreateModal, setShowCreateModal] = useState(
    openCreateModalInitially,
  );
  const [crimeNumber, setCrimeNumber] = useState("");
  const [incidentDate, setIncidentDate] = useState("");
  const [policeStation, setPoliceStation] = useState("");
  const [district, setDistrict] = useState("");
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [createError, setCreateError] = useState<string | null>(null);
  const [isCreating, setIsCreating] = useState(false);

  useEffect(() => {
    if (openCreateModalInitially) {
      setShowCreateModal(true);
      onConsumeCreateFlag?.();
    }
  }, [openCreateModalInitially, onConsumeCreateFlag]);

  const loadCases = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchCases(token, {
        q: searchQuery.trim() || undefined,
        status: statusFilter,
        page,
        pageSize: 8,
      });
      setItems(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases.");
    } finally {
      setIsLoading(false);
    }
  }, [page, searchQuery, statusFilter, token]);

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  const handleCreateSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    setCreateError(null);
    if (
      !crimeNumber.trim() ||
      !incidentDate ||
      !policeStation.trim() ||
      !district.trim() ||
      !title.trim() ||
      !description.trim()
    ) {
      setCreateError("All case registration fields are required.");
      return;
    }

    setIsCreating(true);
    try {
      const created = await createCaseApi(token, {
        crime_number: crimeNumber.trim(),
        incident_date: incidentDate,
        police_station: policeStation.trim(),
        district: district.trim(),
        title: title.trim(),
        description: description.trim(),
      });
      setShowCreateModal(false);
      setCrimeNumber("");
      setIncidentDate("");
      setPoliceStation("");
      setDistrict("");
      setTitle("");
      setDescription("");
      onSelectCase(created.id);
    } catch (err) {
      setCreateError(
        err instanceof Error ? err.message : "Unable to create case.",
      );
    } finally {
      setIsCreating(false);
    }
  };

  const columns: DataTableColumn<CaseListItem>[] = [
    {
      key: "crime_number",
      header: "Case No.",
      mono: true,
      render: (row) => (
        <button
          type="button"
          onClick={() => onSelectCase(row.id)}
          className="font-semibold text-obsidian hover:text-crimson underline-offset-2 hover:underline text-left"
        >
          {row.crime_number}
        </button>
      ),
    },
    {
      key: "incident_date",
      header: "Incident Date",
      mono: true,
      render: (row) => row.incident_date,
    },
    {
      key: "police_station",
      header: "Station",
      render: (row) => row.police_station,
    },
    {
      key: "district",
      header: "District",
      render: (row) => row.district,
    },
    {
      key: "status",
      header: "Status",
      render: (row) => (
        <Badge tone={statusBadgeTone(row.status)} mono>
          {row.status.replace(/_/g, " ").toUpperCase()}
        </Badge>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      align: "right",
      render: (row) => (
        <div className="relative inline-flex items-center gap-1.5">
          <Button
            variant="ivory"
            size="sm"
            onClick={() => onSelectCase(row.id)}
          >
            Open
          </Button>
          <button
            type="button"
            aria-label={`More actions for ${row.crime_number}`}
            onClick={() =>
              setOpenMenuCaseId((prev) => (prev === row.id ? null : row.id))
            }
            className="p-1.5 rounded-sm border border-stone/40 bg-white hover:bg-ivory text-obsidian"
          >
            <MoreHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          {openMenuCaseId === row.id && (
            <div className="absolute right-0 top-9 z-30 w-44 bg-white border border-stone/50 rounded-md shadow-elevated py-1 text-left">
              <button
                type="button"
                onClick={() => {
                  setOpenMenuCaseId(null);
                  onSelectCase(row.id);
                }}
                className="w-full px-3 py-1.5 text-xs text-obsidian hover:bg-ivory flex items-center gap-2"
              >
                <FolderOpen className="h-3.5 w-3.5 text-crimson" />
                View Case &amp; Timeline
              </button>
              <button
                type="button"
                onClick={() => {
                  setOpenMenuCaseId(null);
                  onAssignFolder(row.id);
                }}
                className="w-full px-3 py-1.5 text-xs text-obsidian hover:bg-ivory flex items-center gap-2"
              >
                <FolderInput className="h-3.5 w-3.5 text-crimson" />
                Assign Evidence Folder
              </button>
            </div>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      {/* Header + Search + Status Filter matching Panel 3 of mockup */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-3xl font-sans font-bold text-obsidian tracking-tight">
            Case Management
          </h1>
          <p className="text-sm text-obsidian/70 mt-1">
            Manage and track all investigation cases ({total} assigned)
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative w-64">
            <Search
              className="h-4 w-4 text-obsidian/45 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <input
              type="search"
              aria-label="Search cases"
              placeholder="Search cases..."
              value={searchQuery}
              onChange={(e) => {
                setPage(1);
                setSearchQuery(e.target.value);
              }}
              className="w-full h-10 pl-9 pr-3 text-sm bg-white/90 text-obsidian border border-stone/45 rounded-md placeholder:text-obsidian/45 focus:border-obsidian"
            />
          </div>

          <select
            aria-label="Filter by case status"
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value);
            }}
            className="h-10 px-3 text-sm bg-white/90 text-obsidian border border-stone/45 rounded-md focus:border-obsidian"
          >
            <option value="all">All Status</option>
            <option value="open">Open</option>
            <option value="in_progress">In Progress</option>
            <option value="pending_review">Pending Review</option>
            <option value="reopened">Reopened</option>
            <option value="closed">Closed</option>
          </select>

          {onOpenSampleCase && (
            <Button
              variant="ivory"
              size="md"
              isLoading={isLoadingSampleCase}
              onClick={onOpenSampleCase}
            >
              Sample UPI Fraud Case
            </Button>
          )}
        </div>
      </div>

      {error && (
        <AlertBanner tone="critical" title="Case Directory Error" message={error} />
      )}

      {/* Case Table Card */}
      <section className="bg-white/90 border border-stone/40 rounded-lg shadow-[0_2px_12px_rgba(23,23,23,0.06)] p-5 space-y-4">
        <DataTable
          caption="Assigned investigation cases directory"
          columns={columns}
          rows={items}
          getRowKey={(row) => row.id}
          isLoading={isLoading && items.length === 0}
          emptyState={
            <EmptyState
              surface="ivory"
              icon={<FolderOpen className="h-5 w-5" aria-hidden="true" />}
              title="No Investigation Cases Found"
              description={
                searchQuery || statusFilter !== "all"
                  ? "No cases match your current search or status filter."
                  : "Create your first investigation case to assign an evidence folder and begin analysis."
              }
              action={
                <Button
                  variant="danger"
                  size="md"
                  leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
                  onClick={() => setShowCreateModal(true)}
                  className="bg-[#672323] hover:bg-[#531B1B] rounded-md"
                >
                  New Case
                </Button>
              }
            />
          }
        />

        {/* Bottom Action & Pagination Strip matching Panel 3 */}
        <div className="flex flex-wrap items-center justify-between gap-4 pt-1">
          <Button
            variant="danger"
            size="md"
            leftIcon={<Plus className="h-4 w-4" aria-hidden="true" />}
            onClick={() => setShowCreateModal(true)}
            className="bg-[#672323] hover:bg-[#531B1B] rounded-md"
          >
            New Case
          </Button>

          <div className="flex items-center gap-1.5 text-xs font-mono">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              aria-label="Previous page"
              className="h-8 w-8 inline-flex items-center justify-center rounded-sm border border-stone/40 bg-white text-obsidian disabled:opacity-40"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
            <span className="px-3 py-1 rounded-sm bg-ivory border border-stone/40 text-obsidian font-semibold">
              {page} / {totalPages}
            </span>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              aria-label="Next page"
              className="h-8 w-8 inline-flex items-center justify-center rounded-sm border border-stone/40 bg-white text-obsidian disabled:opacity-40"
            >
              <ChevronRight className="h-4 w-4" />
            </button>
          </div>
        </div>
      </section>

      {/* Interactive Create New Case Modal */}
      {showCreateModal && (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="create-case-modal-title"
          className="fixed inset-0 z-50 bg-obsidian/70 backdrop-blur-[2px] flex items-center justify-center p-4"
        >
          <div className="w-full max-w-xl bg-ivory text-obsidian border border-stone/60 rounded-lg shadow-elevated overflow-hidden">
            <header className="px-6 py-4 bg-obsidian text-ivory flex items-center justify-between">
              <div>
                <h2
                  id="create-case-modal-title"
                  className="text-base font-bold text-ivory"
                >
                  Register New Investigation Case
                </h2>
                <p className="text-xs text-stone">
                  Evidence folder is assigned manually in the next step (never auto-selected).
                </p>
              </div>
              <button
                type="button"
                aria-label="Close modal"
                onClick={() => setShowCreateModal(false)}
                className="p-1 text-stone hover:text-ivory"
              >
                <X className="h-4 w-4" />
              </button>
            </header>

            <form onSubmit={handleCreateSubmit} className="p-6 space-y-4">
              {createError && (
                <AlertBanner
                  tone="critical"
                  title="Registration Error"
                  message={createError}
                />
              )}

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Crime / FIR Number"
                  surface="ivory"
                  placeholder="e.g. FIR-2026-1047"
                  value={crimeNumber}
                  onChange={(e) => setCrimeNumber(e.target.value)}
                  required
                />
                <Input
                  label="Incident Date"
                  surface="ivory"
                  type="date"
                  value={incidentDate}
                  onChange={(e) => setIncidentDate(e.target.value)}
                  required
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Input
                  label="Police Station"
                  surface="ivory"
                  placeholder="e.g. Central Cyber PS"
                  value={policeStation}
                  onChange={(e) => setPoliceStation(e.target.value)}
                  required
                />
                <Input
                  label="District"
                  surface="ivory"
                  placeholder="e.g. Chennai"
                  value={district}
                  onChange={(e) => setDistrict(e.target.value)}
                  required
                />
              </div>

              <Input
                label="Case Title / Offence Category"
                surface="ivory"
                placeholder="e.g. Online Financial Fraud & Mule Account Investigation"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                required
              />

              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="case-description"
                  className="text-xs font-medium tracking-wide uppercase text-obsidian/80"
                >
                  Case Description
                </label>
                <textarea
                  id="case-description"
                  rows={3}
                  placeholder="Summarize initial complaint details and investigation scope..."
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  className="p-3 rounded-sm text-sm bg-white/85 text-obsidian border border-stone/50 placeholder:text-obsidian/45 focus:border-obsidian"
                  required
                />
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <Button
                  type="button"
                  variant="ivory"
                  onClick={() => setShowCreateModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="danger"
                  isLoading={isCreating}
                  className="bg-[#672323] hover:bg-[#531B1B]"
                >
                  Create Case
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
