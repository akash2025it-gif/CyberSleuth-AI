import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  ChevronRight,
  Clock,
  Edit3,
  FolderInput,
  Link2,
  Lock,
  MessageSquare,
  Plus,
  RefreshCw,
  RotateCcw,
  Send,
  X,
} from "lucide-react";
import gavelCardImg from "../../assets/images/case-gavel-card.jpg";
import { AlertBanner, Badge, Button, Input } from "../ui";
import { CaseEvidenceWorkspace } from "../evidence/CaseEvidenceWorkspace";
import {
  changeCaseStatusApi,
  createCaseIndicator,
  fetchCaseDetail,
  fetchCaseIndicators,
  fetchCaseMemory,
  fetchCrossCaseMatches,
  postCaseMemoryMessage,
  updateCaseApi,
} from "../../lib/api";
import type {
  CaseDetailResponse,
  CaseIndicatorItem,
  CaseMemoryContextResponse,
  CrossCaseMatchesResponse,
  IndicatorType,
} from "../../types/auth";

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
  const [editIncidentDate, setEditIncidentDate] = useState("");
  const [editStation, setEditStation] = useState("");
  const [editDistrict, setEditDistrict] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [isSavingEdit, setIsSavingEdit] = useState(false);

  const [showStatusModal, setShowStatusModal] = useState(false);
  const [nextStatus, setNextStatus] = useState("in_progress");
  const [statusReason, setStatusReason] = useState("");
  const [isSavingStatus, setIsSavingStatus] = useState(false);

  // FR-11.1–11.3 Persistent Case Conversation Memory
  const [memoryContext, setMemoryContext] =
    useState<CaseMemoryContextResponse | null>(null);
  const [messageInput, setMessageInput] = useState("");
  const [messageLanguage, setMessageLanguage] = useState("en");
  const [isSendingMessage, setIsSendingMessage] = useState(false);

  // FR-2.4 Cross-Case Common Data & Indicators
  const [indicators, setIndicators] = useState<CaseIndicatorItem[]>([]);
  const [crossMatches, setCrossMatches] =
    useState<CrossCaseMatchesResponse | null>(null);
  const [indType, setIndType] = useState<IndicatorType>("phone");
  const [indValue, setIndValue] = useState("");
  const [indSourceRef, setIndSourceRef] = useState("");
  const [isAddingIndicator, setIsAddingIndicator] = useState(false);

  const loadDetail = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const res = await fetchCaseDetail(token, caseId);
      setDetail(res);
      setEditTitle(res.title);
      setEditIncidentDate(res.incident_date);
      setEditStation(res.police_station);
      setEditDistrict(res.district);
      setEditDescription(res.description);

      const [memRes, indRes, matchRes] = await Promise.all([
        fetchCaseMemory(token, caseId).catch(() => null),
        fetchCaseIndicators(token, caseId).catch(() => []),
        fetchCrossCaseMatches(token, caseId).catch(() => null),
      ]);
      if (memRes) setMemoryContext(memRes);
      setIndicators(indRes);
      if (matchRes) setCrossMatches(matchRes);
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
        incident_date: editIncidentDate || undefined,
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

  const handleSaveMemoryMessage = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!messageInput.trim()) return;
    setIsSendingMessage(true);
    setError(null);
    try {
      await postCaseMemoryMessage(token, caseId, {
        role: "user",
        content: messageInput.trim(),
        language: messageLanguage,
      });
      setMessageInput("");
      const updatedMem = await fetchCaseMemory(token, caseId);
      setMemoryContext(updatedMem);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "Failed to persist conversation message.",
      );
    } finally {
      setIsSendingMessage(false);
    }
  };

  const handleAddIndicator = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!indValue.trim() || !indSourceRef.trim()) return;
    setIsAddingIndicator(true);
    setError(null);
    try {
      await createCaseIndicator(token, caseId, {
        indicator_type: indType,
        raw_value: indValue.trim(),
        source_type: "case_intake",
        source_reference: indSourceRef.trim(),
      });
      setIndValue("");
      setIndSourceRef("");
      const [indRes, matchRes] = await Promise.all([
        fetchCaseIndicators(token, caseId),
        fetchCrossCaseMatches(token, caseId),
      ]);
      setIndicators(indRes);
      setCrossMatches(matchRes);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to register indicator.",
      );
    } finally {
      setIsAddingIndicator(false);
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
      <div className="max-w-7xl mx-auto py-12 text-xs font-mono text-forensic-cyan">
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
    <div className="max-w-7xl mx-auto space-y-5 cs-fade-in">
      {/* Breadcrumb + Header Actions */}
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1.5">
          <nav
            aria-label="Breadcrumb"
            className="flex items-center gap-1.5 text-xs text-slate-400"
          >
            <button
              type="button"
              onClick={onBackToCases}
              className="hover:text-white font-medium"
            >
              Cases
            </button>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="font-mono font-semibold text-forensic-cyan">
              {detail.crime_number}
            </span>
          </nav>

          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white tracking-tight">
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

          <p className="text-sm text-slate-300">
            {detail.title} &bull; {detail.incident_date} &bull;{" "}
            {detail.police_station}, {detail.district}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="secondary"
            size="sm"
            leftIcon={<Edit3 className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />}
            onClick={() => setShowEditModal(true)}
          >
            Edit Case
          </Button>
          <Button
            variant="secondary"
            size="sm"
            leftIcon={<RefreshCw className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />}
            onClick={() => {
              setNextStatus(isClosed ? "in_progress" : "pending_review");
              setShowStatusModal(true);
            }}
          >
            Change Status
          </Button>
          <Button
            variant="secondary"
            size="sm"
            className="text-red-300 border-red-500/40 hover:border-red-400"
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

      {/* Interactive Sub-Tabs */}
      <div className="border-b border-slate-800 flex items-center gap-6">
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
                  ? "border-forensic-cyan text-white font-semibold"
                  : "border-transparent text-slate-400 hover:text-slate-100"
              }`}
            >
              {label}
            </button>
          );
        })}
      </div>

      {/* Main Content Card */}
      <section className="cs-glass-card rounded-xl p-6">
        {(activeTab === "timeline" || activeTab === "activity" || activeTab === "overview") && (
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
            {/* Left Vertical Chronological Timeline */}
            <div className="lg:col-span-5 space-y-4">
              <h2 className="text-sm font-semibold text-forensic-cyan uppercase tracking-wider font-mono">
                {activeTab === "overview"
                  ? "Latest Case Events"
                  : "Chronological Timeline"}
              </h2>
              <ol className="relative border-l-2 border-forensic-cyan/40 ml-2 space-y-5 pl-5">
                {detail.activities.map((act) => (
                  <li key={act.id} className="relative">
                    <span
                      aria-hidden="true"
                      className="absolute -left-[27px] top-1 h-3 w-3 rounded-full bg-forensic-cyan border-2 border-navy-950 shadow-[0_0_8px_rgba(34,211,238,0.8)]"
                    />
                    <p className="text-[11px] font-mono text-slate-400 flex items-center gap-1.5">
                      <Clock className="h-3 w-3 text-forensic-cyan" aria-hidden="true" />
                      {new Date(act.created_at).toLocaleString()}
                    </p>
                    <p className="text-sm font-semibold text-white mt-0.5">
                      {act.summary}
                    </p>
                    <p className="text-[11px] font-mono text-slate-500">
                      {act.action_type}
                    </p>
                  </li>
                ))}
              </ol>
            </div>

            {/* Middle Case Summary Card */}
            <div className="lg:col-span-4 bg-navy-900/85 border border-slate-700/70 rounded-xl p-5 space-y-3">
              <h2 className="text-base font-semibold text-white">
                Case Summary
              </h2>
              <dl className="space-y-2.5 text-xs">
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Crime Number</dt>
                  <dd className="font-mono font-semibold text-forensic-cyan">
                    {detail.crime_number}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Police Station</dt>
                  <dd className="font-medium text-white">
                    {detail.police_station}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">District</dt>
                  <dd className="font-medium text-white">
                    {detail.district}
                  </dd>
                </div>
                <div className="flex justify-between gap-3">
                  <dt className="text-slate-400">Evidence Folder</dt>
                  <dd className="font-mono text-right text-slate-200 truncate max-w-[200px]">
                    {detail.evidence_folder_path ||
                      (detail.crime_number.includes("DEMO")
                        ? "Synthetic Demo Bundle (Sealed)"
                        : "Not assigned")}
                  </dd>
                </div>
                <div className="pt-2 border-t border-slate-800 space-y-1">
                  <dt className="text-slate-400">Description</dt>
                  <dd className="text-slate-200 leading-relaxed">
                    {detail.description}
                  </dd>
                </div>
              </dl>

              <div className="pt-2">
                <Button
                  variant="primary"
                  size="sm"
                  className="w-full"
                  leftIcon={<FolderInput className="h-3.5 w-3.5" aria-hidden="true" />}
                  onClick={() => onAssignFolder(detail.id)}
                >
                  {detail.evidence_folder_path
                    ? "Manage Evidence Folder"
                    : "Assign Evidence Folder"}
                </Button>
              </div>
            </div>

            {/* Right Forensic Card */}
            <div className="lg:col-span-3">
              <div className="overflow-hidden rounded-xl border border-slate-700/70 shadow-panel bg-navy-950">
                <img
                  src={gavelCardImg}
                  alt="Legal case docket and gavel"
                  className="w-full h-48 object-cover object-center opacity-85"
                />
                <div className="px-3.5 py-2.5 bg-navy-950 border-t border-slate-800 text-forensic-cyan text-[11px] font-mono">
                  Isolated Memory Scope: case:{detail.id.slice(0, 8)}
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === "overview" && (
          <div className="mt-6 pt-6 border-t border-slate-800 grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Persistent Case Conversation Memory (FR-11.1–11.3) */}
            <div className="bg-navy-900/80 border border-slate-700/60 rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <MessageSquare className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />
                  <h3 className="text-sm font-semibold text-white">
                    Case Conversation Memory
                  </h3>
                </div>
                <Badge tone="accent" mono>
                  {memoryContext?.message_count ?? 0} SAVED
                </Badge>
              </div>
              <p className="text-[11px] text-slate-400">
                Persisted in local database and strictly isolated to{" "}
                <span className="font-mono text-forensic-cyan">{detail.crime_number}</span>. History
                restores automatically whenever this case is reopened.
              </p>

              <div className="max-h-48 overflow-y-auto space-y-2 pr-1">
                {!memoryContext || memoryContext.messages.length === 0 ? (
                  <p className="text-xs text-slate-500 italic py-2">
                    No conversation memory messages saved for this case yet.
                  </p>
                ) : (
                  memoryContext.messages.map((msg) => (
                    <div
                      key={msg.id}
                      className="p-3 rounded-lg bg-navy-950/90 border border-slate-800 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between text-[10px] font-mono text-slate-400">
                        <span className="text-forensic-cyan">
                          {msg.role.toUpperCase()} ({msg.language})
                        </span>
                        <span>
                          {new Date(msg.created_at).toLocaleString()}
                        </span>
                      </div>
                      <p className="text-slate-100">{msg.content}</p>
                    </div>
                  ))
                )}
              </div>

              <form onSubmit={handleSaveMemoryMessage} className="space-y-2.5">
                <div className="flex gap-2">
                  <select
                    aria-label="Conversation language"
                    value={messageLanguage}
                    onChange={(e) => setMessageLanguage(e.target.value)}
                    className="h-9 px-2.5 text-xs bg-navy-950 border border-slate-700 rounded-md text-slate-100"
                  >
                    <option value="en">English</option>
                    <option value="ta">Tamil</option>
                    <option value="mixed">Tamil-English</option>
                  </select>
                  <input
                    type="text"
                    aria-label="Case conversation message"
                    placeholder="Add case-specific investigation note or prompt..."
                    value={messageInput}
                    onChange={(e) => setMessageInput(e.target.value)}
                    className="flex-1 h-9 px-3 text-xs bg-navy-950 border border-slate-700 rounded-md text-white placeholder:text-slate-500"
                  />
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    isLoading={isSendingMessage}
                    leftIcon={<Send className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Save
                  </Button>
                </div>
              </form>
            </div>

            {/* Cross-Case Common Data Identification (FR-2.4) */}
            <div className="bg-navy-900/80 border border-slate-700/60 rounded-xl p-5 space-y-4">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <Link2 className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />
                  <h3 className="text-sm font-semibold text-white">
                    Cross-Case Common Data
                  </h3>
                </div>
                <div className="flex items-center gap-1.5">
                  {crossMatches?.parsed_evidence_available && (
                    <Badge tone="accent" mono>
                      PARSED RECORDS INDEXED
                    </Badge>
                  )}
                  <Badge tone="ivory" mono>
                    {crossMatches?.matches.length ?? 0} MATCHES
                  </Badge>
                </div>
              </div>
              <p className="text-[11px] text-slate-400 leading-relaxed">
                {crossMatches?.coverage_note ??
                  "Evaluates registered case indicators and file hashes across your authorized cases."}
              </p>

              <form
                onSubmit={handleAddIndicator}
                className="grid grid-cols-1 sm:grid-cols-12 gap-2"
              >
                <select
                  aria-label="Indicator type"
                  value={indType}
                  onChange={(e) => setIndType(e.target.value as IndicatorType)}
                  className="sm:col-span-3 h-9 px-2 text-xs bg-navy-950 border border-slate-700 rounded-md text-slate-100"
                >
                  <option value="phone">Phone</option>
                  <option value="imei">IMEI</option>
                  <option value="bank_account">Bank Acct</option>
                  <option value="name">Name</option>
                  <option value="ip_address">IP Address</option>
                </select>
                <input
                  type="text"
                  aria-label="Indicator value"
                  placeholder="Value (e.g. 9876543210)"
                  value={indValue}
                  onChange={(e) => setIndValue(e.target.value)}
                  className="sm:col-span-4 h-9 px-2.5 text-xs bg-navy-950 border border-slate-700 rounded-md text-white placeholder:text-slate-500"
                />
                <input
                  type="text"
                  aria-label="Indicator source reference"
                  placeholder="Source (e.g. FIR p.2)"
                  value={indSourceRef}
                  onChange={(e) => setIndSourceRef(e.target.value)}
                  className="sm:col-span-3 h-9 px-2.5 text-xs bg-navy-950 border border-slate-700 rounded-md text-white placeholder:text-slate-500"
                />
                <Button
                  type="submit"
                  variant="secondary"
                  size="sm"
                  isLoading={isAddingIndicator}
                  leftIcon={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}
                  className="sm:col-span-2"
                >
                  Add
                </Button>
              </form>

              {indicators.length > 0 && (
                <p className="text-[11px] font-mono text-slate-400">
                  Registered in this case: {indicators.length} indicator(s)
                </p>
              )}

              <div className="max-h-36 overflow-y-auto space-y-2 pr-1">
                {!crossMatches || crossMatches.matches.length === 0 ? (
                  <p className="text-xs text-slate-500 italic">
                    No verified cross-case common-data matches found across your
                    other assigned cases.
                  </p>
                ) : (
                  crossMatches.matches.map((m, idx) => {
                    const curSources =
                      m.current_case_sources && m.current_case_sources.length > 0
                        ? m.current_case_sources
                        : [
                            {
                              source_type: m.current_case_source_type,
                              source_reference: m.current_case_source_reference,
                              evidence_filename: m.current_evidence_filename,
                            },
                          ];
                    const matchSources =
                      m.matched_case_sources && m.matched_case_sources.length > 0
                        ? m.matched_case_sources
                        : [
                            {
                              source_type: m.matched_source_type,
                              source_reference: m.matched_source_reference,
                              evidence_filename: m.matched_evidence_filename,
                            },
                          ];
                    const fmtSrc = (s: {
                      source_type: string;
                      source_reference: string;
                      evidence_filename?: string | null;
                    }) =>
                      `[${s.source_type.toUpperCase()}] ${s.source_reference}${
                        s.evidence_filename && !s.source_reference.startsWith(s.evidence_filename)
                          ? ` (${s.evidence_filename})`
                          : ""
                      }`;

                    return (
                      <div
                        key={`${m.matched_case_id}-${m.indicator_type}-${idx}`}
                        className="p-3 rounded-lg bg-navy-950/90 border border-slate-800 text-xs space-y-1"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                          <span className="font-semibold text-forensic-cyan">
                            {m.indicator_type.toUpperCase()}: {m.normalized_value}
                          </span>
                          <span className="text-white font-semibold">
                            &rarr; {m.matched_crime_number} ({m.matched_case_title})
                          </span>
                        </div>
                        <p className="text-[11px] font-mono text-slate-400">
                          {curSources.map(fmtSrc).join(" + ")} &harr;{" "}
                          {matchSources.map(fmtSrc).join(" + ")}
                        </p>
                        {m.ambiguity_warning && (
                          <p className="text-[11px] text-amber-300 flex items-start gap-1">
                            <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-400" />
                            <span>{m.ambiguity_warning}</span>
                          </p>
                        )}
                      </div>
                    );
                  })
                )}
              </div>
            </div>
          </div>
        )}

        {activeTab === "evidence" && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-4">
              <div>
                <h2 className="text-base font-semibold text-white">
                  Case Evidence Folder &amp; Integrity Status
                </h2>
                <p className="text-xs text-slate-400 mt-0.5">
                  Each case is restricted to exactly one manually selected local folder. Original files remain strictly read-only.
                </p>
              </div>
              <Button
                variant="primary"
                size="md"
                leftIcon={<FolderInput className="h-4 w-4" aria-hidden="true" />}
                onClick={() => onAssignFolder(detail.id)}
              >
                {detail.evidence_folder_path
                  ? "Change Assigned Folder"
                  : "Assign Evidence Folder"}
              </Button>
            </div>

            <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 text-xs space-y-1.5">
              <p className="font-semibold text-white">Assigned Folder Path</p>
              <p className="font-mono text-forensic-cyan">
                {detail.evidence_folder_path ??
                  "No evidence folder assigned yet. Click 'Assign Evidence Folder' to select one manually."}
              </p>
            </div>

            <CaseEvidenceWorkspace
              token={token}
              caseId={detail.id}
              evidenceFolderPath={detail.evidence_folder_path}
              onAssignFolder={() => onAssignFolder(detail.id)}
            />
          </div>
        )}
      </section>

      {/* Edit Case Modal */}
      {showEditModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-lg bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold">Edit Case Details</h2>
              <button
                type="button"
                aria-label="Close edit modal"
                onClick={() => setShowEditModal(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <form onSubmit={handleSaveEdit} className="p-5 space-y-3.5">
              <Input
                label="Case Title"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                required
              />
              <Input
                label="Incident Date"
                type="date"
                value={editIncidentDate}
                onChange={(e) => setEditIncidentDate(e.target.value)}
                required
              />
              <div className="grid grid-cols-2 gap-3">
                <Input
                  label="Police Station"
                  value={editStation}
                  onChange={(e) => setEditStation(e.target.value)}
                  required
                />
                <Input
                  label="District"
                  value={editDistrict}
                  onChange={(e) => setEditDistrict(e.target.value)}
                  required
                />
              </div>
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="edit-case-desc"
                  className="text-xs font-medium uppercase text-slate-300"
                >
                  Description
                </label>
                <textarea
                  id="edit-case-desc"
                  rows={3}
                  value={editDescription}
                  onChange={(e) => setEditDescription(e.target.value)}
                  className="p-2.5 rounded-md text-sm bg-navy-950 text-white border border-slate-700"
                  required
                />
              </div>
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setShowEditModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  isLoading={isSavingEdit}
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
          className="fixed inset-0 z-50 bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-md bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold">Update Case Status</h2>
              <button
                type="button"
                aria-label="Close status modal"
                onClick={() => setShowStatusModal(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <form onSubmit={handleStatusSubmit} className="p-5 space-y-3.5">
              <div className="flex flex-col gap-1.5">
                <label
                  htmlFor="status-select"
                  className="text-xs font-medium uppercase text-slate-300"
                >
                  Target Status
                </label>
                <select
                  id="status-select"
                  value={nextStatus}
                  onChange={(e) => setNextStatus(e.target.value)}
                  className="h-10 px-3 rounded-md text-sm bg-navy-950 text-white border border-slate-700"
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
                placeholder="Enter official reason for status change"
                value={statusReason}
                onChange={(e) => setStatusReason(e.target.value)}
                required
              />
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  variant="secondary"
                  onClick={() => setShowStatusModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  isLoading={isSavingStatus}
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
