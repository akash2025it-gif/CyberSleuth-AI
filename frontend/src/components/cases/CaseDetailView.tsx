import React, { useCallback, useEffect, useState } from "react";
import {
  ChevronRight,
  Clock,
  Edit3,
  FolderInput,
  Lock,
  RefreshCw,
  RotateCcw,
  X,
} from "lucide-react";
import gavelCardImg from "../../assets/images/case-gavel-card.jpg";
import { AlertBanner, Badge, Button, Input } from "../ui";
import {
  changeCaseStatusApi,
  fetchCaseDetail,
  updateCaseApi,
} from "../../lib/api";
import type { CaseDetailResponse } from "../../types/auth";

interface CaseDetailViewProps {
  token: string;
  caseId: string;
  onBackToCases: () => void;
  onAssignFolder: (caseId: string) => void;
}

type DetailTab = "overview" | "evidence" | "activity" | "timeline";

export const CaseDetailView: React.FC<CaseDetailViewProps> = ({
  token,
  caseId,
  onBackToCases,
  onAssignFolder,
}) => {
  const [detail, setDetail] = useState<CaseDetailResponse | null>(null);
  const [activeTab, setActiveTab] = useState<DetailTab>("timeline");
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Modals
  const [showEditModal, setShowEditModal] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editStation, setEditStation] = useState("");
  const [editDistrict, setEditDistrict] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [isSavingEdit, setIsSavingEdit] = useState(false);

  const [showStatusModal, setShowStatusModal] = useState(false);
  const [nextStatus, setNextStatus] = useState("in_progress");
  const [statusReason, setStatusReason] = useState("");
  const [isSavingStatus, setIsSavingStatus] = useState(false);

  const loadDetail = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchCaseDetail(token, caseId);
      setDetail(res);
      setEditTitle(res.title);
      setEditStation(res.police_station);
      setEditDistrict(res.district);
      setEditDescription(res.description);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load case details.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [caseId, token]);

  useEffect(() => {
    void loadDetail();
  }, [loadDetail]);

  const handleSaveEdit = async (event: React.FormEvent) => {
    event.preventDefault();
    setIsSavingEdit(true);
    setError(null);
    try {
      const updated = await updateCaseApi(token, caseId, {
        title: editTitle,
        police_station: editStation,
        district: editDistrict,
        description: editDescription,
      });
      setDetail(updated);
      setShowEditModal(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed.");
    } finally {
      setIsSavingEdit(false);
    }
  };

  const handleStatusSubmit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!statusReason.trim()) return;
    setIsSavingStatus(true);
    setError(null);
    try {
      const updated = await changeCaseStatusApi(token, caseId, {
        status: nextStatus,
        reason: statusReason.trim(),
      });
      setDetail(updated);
      setStatusReason("");
      setShowStatusModal(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Status update failed.");
    } finally {
      setIsSavingStatus(false);
    }
  };

  if (isLoading && !detail) {
    return (
      <div className="max-w-7xl mx-auto py-12 text-xs font-mono text-obsidian/70">
        Loading isolated case dossier...
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="max-w-3xl mx-auto space-y-4">
        <AlertBanner
          tone="critical"
          title="Case Unavailable"
          message={error || "Case record could not be loaded."}
        />
        <Button variant="ivory" onClick={onBackToCases}>
          Back to Cases
        </Button>
      </div>
    );
  }

  const isClosed = detail.status === "closed";

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      {/* Breadcrumb + Header Actions matching Panel 4 of mockup */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-1.5 text-xs text-obsidian/70"
          >
            <button
              type="button"
              onClick={onBackToCases}
              className="hover:text-obsidian font-medium"
            >
              Cases
            </button>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="font-mono font-semibold text-obsidian">
              {detail.crime_number}
            </span>
          </nav>

          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-3xl font-sans font-bold text-obsidian tracking-tight">
              {detail.crime_number}
            </h1>
            <Badge tone="accent" mono>
              {detail.status.replace(/_/g, " ").toUpperCase()}
            </Badge>
            {detail.reopened_count > 0 && (
              <Badge tone="warning" mono>
                REOPENED ×{detail.reopened_count}
              </Badge>
            )}
          </div>

          <p className="text-sm text-obsidian/75">
            {detail.title} &bull; {detail.incident_date} &bull;{" "}
            {detail.police_station}, {detail.district}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="ivory"
            size="sm"
            leftIcon={<Edit3 className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => setShowEditModal(true)}
          >
            Edit Case
          </Button>
          <Button
            variant="ivory"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => {
              setNextStatus(isClosed ? "in_progress" : "pending_review");
              setShowStatusModal(true);
            }}
          >
            Change Status
          </Button>
          <Button
            variant="ivory"
            size="sm"
            className="text-crimson border-crimson/35 hover:border-crimson"
            leftIcon={
              isClosed ? (
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Lock className="h-3.5 w-3.5" aria-hidden="true" />
              )
            }
            onClick={() => {
              setNextStatus(isClosed ? "reopened" : "closed");
              setShowStatusModal(true);
            }}
          >
            {isClosed ? "Reopen Case" : "Close Case"}
          </Button>
        </div>
      </div>

      {error && (
        <AlertBanner tone="critical" title="Case Error" message={error} />
      )}

      {/* Interactive Sub-Tabs matching Panel 4 */}
      <div className="border-b border-stone/35 flex items-center gap-6">
        {(
          [
            ["overview", "Overview"],
            ["evidence", "Evidence"],
            ["activity", "Activity"],
            ["timeline", "Timeline"],
          ] as Array<[DetailTab, string]>
        ).map(([tabKey, label]) => {
          const active = activeTab === tabKey;
          return (
            <button
              key={tabKey}
              type="button"
              onClick={() => setActiveTab(tabKey)}
              className={`pb-3 text-sm font-medium border-b-2 transition-colors ${
                active
                  ? "border-crimson text-obsidian font-semibold"
                  : "border-transparent text-obsidian/65 hover:text-obsidian"
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>

      {/* Main Content Card */}
      <section className="bg-white/90 border border-stone/40 rounded-lg shadow-[0_2px_12px_rgba(23,23,23,0.06)] p-6">
        {(activeTab === "timeline" || activeTab === "activity" || activeTab === "overview") && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Vertical Chronological Timeline */}
            <div className="lg:col-span-5 space-y-4">
              <h2 className="text-sm font-semibold text-obsidian uppercase tracking-wider">
                {activeTab === "overview"
                  ? "Latest Case Events"
                  : "Chronological Timeline"}
              </h2>
              <ol className="relative border-l-2 border-stone/35 ml-2 space-y-5 pl-5">
                {detail.activities.map((act) => (
                  <li key={act.id} className="relative">
                    <span
                      aria-hidden="true"
                      className="absolute -left-[27px] top-1 h-3 w-3 rounded-full bg-champagne border-2 border-ivory"
                    />
                    <p className="text-[11px] font-mono text-obsidian/60 flex items-center gap-1.5">
                      <Clock className="h-3 w-3" aria-hidden="true" />
                      {new Date(act.created_at).toLocaleString()}
                    </p>
                    <p className="text-sm font-semibold text-obsidian mt-0.5">
                      {act.summary}
                    </p>
                    <p className="text-[11px] font-mono text-obsidian/55">
                      {act.action_type}
                    </p>
                  </li>
                ))}
              </ol>
            </div>

            {/* Middle Case Summary Card */}
            <div className="lg:col-span-4 bg-ivory/75 border border-stone/35 rounded-md p-5 space-y-3">
              <h2 className="text-base font-semibold text-obsidian">
                Case Summary
              </h2>
              <dl className="space-y-2.5 text-xs">
                <div className="flex justify-between gap-3">
                  <dt className="text-obsidian/65">Crime Number</dt>
                  <dd className="font-mono font-semibold text-obsidian">
                    {detail.crime_number}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-obsidian/65">Police Station</dt>
                  <dd className="font-medium text-obsidian">
                    {detail.police_station}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-obsidian/65">District</dt>
                  <dd className="font-medium text-obsidian">
                    {detail.district}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-obsidian/65">Evidence Folder</dt>
                  <dd className="font-mono text-right text-obsidian truncate max-w-[180px]">
                    {detail.evidence_folder_path || "Not assigned"}
                  </dd>
                </div>
                <div className="pt-2 border-t border-stone/30 space-y-1">
                  <dt className="text-obsidian/65">Description</dt>
                  <dd className="text-obsidian leading-relaxed">
                    {detail.description}
                  </dd>
                </div>
              </dl>

              <div className="pt-2">
                <Button
                  variant="danger"
                  size="sm"
                  className="w-full bg-[#672323] hover:bg-[#531B1B]"
                  leftIcon={<FolderInput className="h-3.5 w-3.5" aria-hidden="true" />}
                  onClick={() => onAssignFolder(detail.id)}
                >
                  {detail.evidence_folder_path
                    ? "Manage Evidence Folder"
                    : "Assign Evidence Folder"}
                </Button>
              </div>
            </div>

            {/* Right Forensic Gavel Image matching Panel 4 */}
            <div className="lg:col-span-3">
              <div className="overflow-hidden rounded-md border border-stone/40 shadow-sm">
                <img
                  src={gavelCardImg}
                  alt="Legal case docket and gavel"
                  className="w-full h-48 object-cover object-center"
                />
                <div className="px-3.5 py-2.5 bg-obsidian text-ivory text-[11px] font-mono">
                  Isolated Memory Scope: case:{detail.id.slice(0, 8)}
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === "evidence" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-obsidian">
                  Case Evidence Folder &amp; Integrity Status
                </h2>
                <p className="text-xs text-obsidian/70 mt-0.5">
                  Each case is restricted to exactly one manually selected local folder. Original files remain strictly read-only.
                </p>
              </div>
              <Button
                variant="danger"
                size="md"
                className="bg-[#672323] hover:bg-[#531B1B]"
                leftIcon={<FolderInput className="h-4 w-4" aria-hidden="true" />}
                onClick={() => onAssignFolder(detail.id)}
              >
                {detail.evidence_folder_path
                  ? "Change Assigned Folder"
                  : "Assign Evidence Folder"}
              </Button>
            </div>

            <div className="p-4 rounded-md bg-ivory/80 border border-stone/40 text-xs space-y-1.5">
              <p className="font-semibold text-obsidian">Assigned Folder Path</p>
              <p className="font-mono text-obsidian/80">
                {detail.evidence_folder_path ??
                  "No evidence folder assigned yet. Click 'Assign Evidence Folder' to select one manually."}
              </p>
            </div>
          </div>
        )}
      </section>

      {/* Edit Case Modal */}
      {showEditModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-obsidian/70 flex items-center justify-center p-4"
        >
          <div className="w-full max-w-lg bg-ivory text-obsidian border border-stone/60 rounded-lg shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-obsidian text-ivory flex items-center justify-between">
              <h2 className="text-sm font-bold">Edit Case Details</h2>
              <button
                type="button"
                aria-label="Close edit modal"
                onClick={() => setShowEditModal(false)}
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <form onSubmit={handleSaveEdit} className="p-5 space-y-3.5">
              <Input
                label="Case Title"
                surface="ivory"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                required
              />
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Police Station"
                  surface="ivory"
                  value={editStation}
                  onChange={(e) => setEditStation(e.target.value)}
                  required
                />
                <Input
                  label="District"
                  surface="ivory"
                  value={editDistrict}
                  onChange={(e) => setEditDistrict(e.target.value)}
                  required
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="edit-case-desc"
                  className="text-xs font-medium uppercase text-obsidian/80"
                >
                  Description
                </label>
                <textarea
                  id="edit-case-desc"
                  rows={3}
                  value={editDescription}
                  onChange={(e) => setEditDescription(e.target.value)}
                  className="p-2.5 rounded-sm text-sm bg-white border border-stone/50"
                  required
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="ivory"
                  onClick={() => setShowEditModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="danger"
                  isLoading={isSavingEdit}
                  className="bg-[#672323] hover:bg-[#531B1B]"
                >
                  Save Changes
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Change Status / Close / Reopen Modal */}
      {showStatusModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-obsidian/70 flex items-center justify-center p-4"
        >
          <div className="w-full max-w-md bg-ivory text-obsidian border border-stone/60 rounded-lg shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-obsidian text-ivory flex items-center justify-between">
              <h2 className="text-sm font-bold">Update Case Status</h2>
              <button
                type="button"
                aria-label="Close status modal"
                onClick={() => setShowStatusModal(false)}
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <form onSubmit={handleStatusSubmit} className="p-5 space-y-3.5">
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="status-select"
                  className="text-xs font-medium uppercase text-obsidian/80"
                >
                  Target Status
                </label>
                <select
                  id="status-select"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                  className="h-10 px-3 rounded-sm text-sm bg-white border border-stone/50"
                >
                  <option value="open">Open</option>
                  <option value="in_progress">In Progress</option>
                  <option value="pending_review">Pending Review</option>
                  <option value="reopened">Reopened</option>
                  <option value="closed">Closed</option>
                </select>
              </div>
              <Input
                label="Reason (Logged to Activity & Audit Trail)"
                surface="ivory"
                placeholder="Enter official reason for status change"
                value={statusReason}
                onChange={(e) => setStatusReason(e.target.value)}
                required
              />
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="ivory"
                  onClick={() => setShowStatusModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="danger"
                  isLoading={isSavingStatus}
                  className="bg-[#672323] hover:bg-[#531B1B]"
                >
                  Confirm Status Change
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
