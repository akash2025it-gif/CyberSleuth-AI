import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Briefcase,
  Clock,
  Compass,
  Cpu,
  GitFork,
  MessageSquare,
  RefreshCw,
  Scale,
  Send,
  ShieldAlert,
  TrendingUp,
} from "lucide-react";
import { AlertBanner, Badge, Button, EmptyState } from "../ui";
import {
  fetchCaseMemory,
  fetchCases,
  fetchEvidenceTimelineApi,
  fetchFindingVerificationsApi,
  fetchIntelligenceOverviewApi,
  fetchInvestigationGuidanceApi,
  fetchLocalModelStatusApi,
  fetchRelationshipGraphApi,
  saveFindingVerificationApi,
  sendInvestigationChatApi,
} from "../../lib/api";
import type {
  CaseConversationMessageItem,
  CaseListItem,
} from "../../types/auth";
import type {
  EvidenceTimelineResponse,
  FindingTargetKind,
  FindingVerificationItem,
  FindingVerificationStatus,
  GraphNodeType,
  IntelligenceOverviewResponse,
  InvestigationChatResponse,
  InvestigationGuidanceResponse,
  LocalModelStatusResponse,
  RelationshipGraphResponse,
  SourceCitationItem,
  TimelineEvidenceType,
} from "../../types/intelligence";
import { RelationshipGraphPanel } from "./RelationshipGraphPanel";

export type IntelligenceTab = "analysis" | "timeline" | "graph" | "chat" | "guidance";

interface IntelligenceWorkspaceViewProps {
  token: string;
  initialCaseId: string | null;
  initialTab?: IntelligenceTab;
  onTabChange?: (tab: IntelligenceTab) => void;
  onOpenEvidence?: (caseId: string) => void;
  onOpenCases: () => void;
}

export const IntelligenceWorkspaceView: React.FC<
  IntelligenceWorkspaceViewProps
> = ({
  token,
  initialCaseId,
  initialTab = "analysis",
  onTabChange,
  onOpenEvidence,
  onOpenCases,
}) => {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(
    initialCaseId ?? "",
  );
  const [activeTab, setActiveTab] = useState<IntelligenceTab>(initialTab);

  useEffect(() => {
    setActiveTab(initialTab);
  }, [initialTab]);

  const switchTab = (next: IntelligenceTab) => {
    setActiveTab(next);
    onTabChange?.(next);
  };

  const [isLoadingCases, setIsLoadingCases] = useState(true);
  const [isLoadingData, setIsLoadingData] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Analytics & Filters (FR-8)
  const [overview, setOverview] = useState<IntelligenceOverviewResponse | null>(
    null,
  );
  const [startHour, setStartHour] = useState<number>(22);
  const [endHour, setEndHour] = useState<number>(5);
  const [windowMinutes, setWindowMinutes] = useState<number>(30);

  // Relationship Graph
  const [graph, setGraph] = useState<RelationshipGraphResponse | null>(null);
  const [isLoadingGraph, setIsLoadingGraph] = useState(false);
  const [selectedNodeTypes, setSelectedNodeTypes] = useState<GraphNodeType[]>([]);
  const [classificationFilter, setClassificationFilter] = useState<string>("all");
  const [minWeight, setMinWeight] = useState<number>(1);
  const [graphSearch, setGraphSearch] = useState<string>("");

  // Unified Chronological Evidence Timeline (FR-8)
  const [timeline, setTimeline] = useState<EvidenceTimelineResponse | null>(null);
  const [isLoadingTimeline, setIsLoadingTimeline] = useState(false);
  const [timelineSources, setTimelineSources] = useState<TimelineEvidenceType[]>([]);
  const [timelineSort, setTimelineSort] = useState<"asc" | "desc">("asc");
  const [showUndatedTimeline, setShowUndatedTimeline] = useState<boolean>(true);

  // Guidance (FR-9)
  const [guidance, setGuidance] =
    useState<InvestigationGuidanceResponse | null>(null);

  // Grounded Chat & Local Model (FR-7, FR-11, FR-15)
  const [modelStatus, setModelStatus] =
    useState<LocalModelStatusResponse | null>(null);
  const [chatHistory, setChatHistory] = useState<
    CaseConversationMessageItem[]
  >([]);
  const [latestChatReply, setLatestChatReply] =
    useState<InvestigationChatResponse | null>(null);
  const [chatQuestion, setChatQuestion] = useState("");
  const [chatLang, setChatLang] = useState<"auto" | "en" | "ta" | "mixed">(
    "auto",
  );
  const [requireLlm, setRequireLlm] = useState(false);
  const [isSendingChat, setIsSendingChat] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [verifications, setVerifications] = useState<FindingVerificationItem[]>([]);
  const [isSavingVerification, setIsSavingVerification] = useState(false);

  const loadCases = useCallback(async () => {
    setIsLoadingCases(true);
    try {
      const res = await fetchCases(token, { page: 1, pageSize: 50 });
      setCases(res.items);
      if (res.items.length > 0) {
        const hasInitial =
          initialCaseId && res.items.some((c) => c.id === initialCaseId);
        setSelectedCaseId((prev) => {
          if (hasInitial && initialCaseId) return initialCaseId;
          if (prev && res.items.some((c) => c.id === prev)) return prev;
          const withFolder = res.items.find((c) => c.evidence_folder_path);
          return (withFolder ?? res.items[0]).id;
        });
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases.");
    } finally {
      setIsLoadingCases(false);
    }
  }, [initialCaseId, token]);

  const loadCaseIntelligence = useCallback(
    async (cid: string) => {
      if (!cid) return;
      setIsLoadingData(true);
      setError(null);
      try {
        const [ovRes, guideRes, msRes, memRes, verRes] = await Promise.all([
          fetchIntelligenceOverviewApi(token, cid, {
            startHour,
            endHour,
            windowMinutes,
          }),
          fetchInvestigationGuidanceApi(token, cid),
          fetchLocalModelStatusApi(token, cid),
          fetchCaseMemory(token, cid),
          fetchFindingVerificationsApi(token, cid).catch(() => []),
        ]);
        setOverview(ovRes);
        setGuidance(guideRes);
        setModelStatus(msRes);
        setChatHistory(memRes.messages);
        setVerifications(verRes);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load case intelligence.",
        );
      } finally {
        setIsLoadingData(false);
      }
    },
    [endHour, startHour, token, windowMinutes],
  );

  const loadGraph = useCallback(
    async (cid: string) => {
      if (!cid) return;
      setIsLoadingGraph(true);
      try {
        const gRes = await fetchRelationshipGraphApi(token, cid, {
          nodeTypes: selectedNodeTypes.length > 0 ? selectedNodeTypes : undefined,
          classification: classificationFilter,
          minWeight,
          q: graphSearch.trim() || undefined,
        });
        setGraph(gRes);
      } catch (err) {
        setError(
          err instanceof Error ? err.message : "Failed to load relationship graph.",
        );
      } finally {
        setIsLoadingGraph(false);
      }
    },
    [classificationFilter, graphSearch, minWeight, selectedNodeTypes, token],
  );

  const handleVerifyFinding = async (params: {
    targetKey: string;
    targetKind: FindingTargetKind;
    targetLabel: string;
    status: FindingVerificationStatus;
    notes?: string;
    sources: SourceCitationItem[];
  }) => {
    if (!selectedCaseId) return;
    setIsSavingVerification(true);
    setError(null);
    try {
      const saved = await saveFindingVerificationApi(token, selectedCaseId, {
        target_key: params.targetKey,
        target_kind: params.targetKind,
        target_label: params.targetLabel,
        status: params.status,
        notes: params.notes || undefined,
        supporting_evidence_refs: params.sources.map((s) => ({
          filename: s.filename,
          raw_reference: s.raw_reference,
          record_type: s.record_type,
          sha256_prefix: s.sha256_prefix ?? null,
        })),
      });
      setVerifications((prev) => {
        const rest = prev.filter((v) => v.target_key !== saved.target_key);
        return [saved, ...rest];
      });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save officer verification.",
      );
    } finally {
      setIsSavingVerification(false);
    }
  };

  const loadTimeline = useCallback(
    async (cid: string) => {
      if (!cid) return;
      setIsLoadingTimeline(true);
      try {
        const tlRes = await fetchEvidenceTimelineApi(token, cid, {
          sourceTypes: timelineSources.length > 0 ? timelineSources : undefined,
          includeUndated: showUndatedTimeline,
          sortOrder: timelineSort,
        });
        setTimeline(tlRes);
      } catch (err) {
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load unified evidence timeline.",
        );
      } finally {
        setIsLoadingTimeline(false);
      }
    },
    [showUndatedTimeline, timelineSort, timelineSources, token],
  );

  useEffect(() => {
    void loadCases();
  }, [loadCases]);

  useEffect(() => {
    if (!selectedCaseId) return;
    setLatestChatReply(null);
    setChatError(null);
    void loadCaseIntelligence(selectedCaseId);
    void loadGraph(selectedCaseId);
    void loadTimeline(selectedCaseId);
  }, [loadCaseIntelligence, loadGraph, loadTimeline, selectedCaseId]);

  const handleToggleNodeType = (t: GraphNodeType) => {
    setSelectedNodeTypes((prev) =>
      prev.includes(t) ? prev.filter((item) => item !== t) : [...prev, t],
    );
  };

  const handleToggleTimelineSource = (src: TimelineEvidenceType) => {
    setTimelineSources((prev) =>
      prev.includes(src) ? prev.filter((item) => item !== src) : [...prev, src],
    );
  };

  const handleSendChat = async (event?: React.FormEvent, overrideQ?: string) => {
    event?.preventDefault();
    const qText = (overrideQ ?? chatQuestion).trim();
    if (!qText || !selectedCaseId) return;
    setIsSendingChat(true);
    setChatError(null);
    try {
      const reply = await sendInvestigationChatApi(token, selectedCaseId, {
        question: qText,
        language: chatLang,
        require_llm_narrative: requireLlm,
      });
      setLatestChatReply(reply);
      setChatQuestion("");
      const updatedMem = await fetchCaseMemory(token, selectedCaseId);
      setChatHistory(updatedMem.messages);
    } catch (err) {
      setChatError(
        err instanceof Error
          ? err.message
          : "Failed to query investigation assistant.",
      );
    } finally {
      setIsSendingChat(false);
    }
  };

  const activeCase = cases.find((c) => c.id === selectedCaseId) ?? null;
  const maxHourCalls = Math.max(
    1,
    ...(overview?.hourly_activity.map((h) => h.call_count) ?? [1]),
  );

  return (
    <div className="space-y-6">
      {/* Header + Case Switcher */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-3xl font-bold tracking-tight text-obsidian">
            Investigation Intelligence &amp; AI Assistant
          </h1>
          <p className="text-xs text-obsidian/70 mt-1">
            Case-isolated evidence correlations, NetworkX entity graphs, and Tamil/English grounded Q&amp;A. Indicators are investigative leads, never proof of guilt.
          </p>
        </div>

        {cases.length > 0 && (
          <div className="flex items-center gap-2 bg-white border border-stone/45 rounded-md px-3 py-1.5">
            <Briefcase className="h-4 w-4 text-obsidian/60" aria-hidden="true" />
            <label
              htmlFor="intel-case-select"
              className="text-xs font-medium text-obsidian/70"
            >
              Case:
            </label>
            <select
              id="intel-case-select"
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
              className="text-xs font-mono font-semibold text-obsidian bg-transparent focus:outline-none"
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.crime_number} — {c.title}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>

      {modelStatus && (
        <div className="px-3.5 py-2 rounded-sm bg-paper border border-stone/35 flex flex-wrap items-center justify-between gap-2 text-[11px] text-obsidian/80">
          <div className="flex items-center gap-2 min-w-0">
            <Cpu className="h-3.5 w-3.5 text-champagne-ink shrink-0" aria-hidden="true" />
            <span className="truncate">{modelStatus.status_message}</span>
          </div>
          <Badge tone={modelStatus.llm_available ? "accent" : "warning"} mono>
            {modelStatus.llm_available
              ? "LOCAL GGUF READY"
              : "DETERMINISTIC RETRIEVAL ONLY"}
          </Badge>
        </div>
      )}

      {error && <AlertBanner tone="critical" title="Intelligence Error" message={error} />}

      {isLoadingCases ? (
        <div className="bg-white/90 rounded-lg border border-stone/40 p-10 text-center text-xs text-obsidian/70">
          Loading authorized cases...
        </div>
      ) : !activeCase ? (
        <EmptyState
          surface="ivory"
          title="No Investigation Cases Found"
          description="Create a case and process evidence files before accessing case-scoped intelligence analysis."
          icon={<Bot className="h-6 w-6" />}
          action={
            <Button variant="danger" size="sm" onClick={onOpenCases}>
              Open Case Management
            </Button>
          }
        />
      ) : (
        <section className="bg-white/90 rounded-lg border border-stone/40 shadow-panel p-5 space-y-5">
          {/* Sub-navigation Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-stone/35 pb-3">
            <div className="flex flex-wrap gap-2">
              {(
                [
                  ["analysis", "Intelligence Analysis", TrendingUp],
                  ["timeline", "Evidence Timeline", Clock],
                  ["graph", "Relationship Graph", GitFork],
                  ["chat", "Investigation Chat (TA / EN)", MessageSquare],
                  ["guidance", "Summary & Guidance", Compass],
                ] as Array<[IntelligenceTab, string, React.FC<{ className?: string }>]>
              ).map(([tabKey, label, IconComp]) => (
                <button
                  key={tabKey}
                  type="button"
                  onClick={() => switchTab(tabKey)}
                  className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-sm text-xs font-medium transition-colors ${
                    activeTab === tabKey
                      ? "bg-[#672323] text-ivory"
                      : "bg-ivory/80 text-obsidian border border-stone/35 hover:bg-ivory"
                  }`}
                >
                  <IconComp className="h-3.5 w-3.5" />
                  <span>{label}</span>
                </button>
              ))}
            </div>

            <Button
              variant="ivory"
              size="sm"
              isLoading={isLoadingData}
              leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => {
                void loadCaseIntelligence(activeCase.id);
                void loadGraph(activeCase.id);
                void loadTimeline(activeCase.id);
              }}
            >
              Refresh Analysis
            </Button>
          </div>

          {/* TAB 1: STRUCTURED INTELLIGENCE ANALYSIS (FR-8) */}
          {activeTab === "analysis" && overview && (
            <div className="space-y-5">
              {/* Evidence Completeness Summary */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                {[
                  ["CDR Records", overview.completeness.cdr_count],
                  ["IPDR Sessions", overview.completeness.ipdr_count],
                  ["CAF Records", overview.completeness.caf_count],
                  ["Bank Txns", overview.completeness.bank_count],
                  ["Doc Extracts", overview.completeness.document_extract_count],
                ].map(([label, count]) => (
                  <div
                    key={String(label)}
                    className="p-3 rounded-sm bg-ivory/75 border border-stone/35"
                  >
                    <span className="text-[11px] text-obsidian/65 block">
                      {label}
                    </span>
                    <strong className="text-lg font-mono text-obsidian">
                      {count}
                    </strong>
                  </div>
                ))}
              </div>

              {overview.completeness.missing_sources.length > 0 && (
                <AlertBanner
                  tone="warning"
                  title="Incomplete Evidence Disclosure"
                  message={`Missing parsed sources in ${overview.crime_number}: ${overview.completeness.missing_sources.join(", ")}.`}
                />
              )}

              {/* Time-Window Filter & Hourly Activity */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <div className="lg:col-span-5 p-4 rounded-md bg-ivory/70 border border-stone/35 space-y-3">
                  <h3 className="text-sm font-semibold text-obsidian">
                    Configurable Window &amp; Night Activity
                  </h3>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <label className="block text-[10px] uppercase text-obsidian/65 mb-1">
                        Start Hr
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={23}
                        value={startHour}
                        onChange={(e) => setStartHour(Number(e.target.value))}
                        className="w-full h-8 px-2 bg-white border border-stone/45 rounded-sm font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] uppercase text-obsidian/65 mb-1">
                        End Hr
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={23}
                        value={endHour}
                        onChange={(e) => setEndHour(Number(e.target.value))}
                        className="w-full h-8 px-2 bg-white border border-stone/45 rounded-sm font-mono"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] uppercase text-obsidian/65 mb-1">
                        Corr Win (m)
                      </label>
                      <input
                        type="number"
                        min={1}
                        max={240}
                        value={windowMinutes}
                        onChange={(e) => setWindowMinutes(Number(e.target.value))}
                        className="w-full h-8 px-2 bg-white border border-stone/45 rounded-sm font-mono"
                      />
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-1">
                    <span className="text-xs font-mono text-obsidian">
                      Window Calls ({startHour}:00–{endHour}:59):{" "}
                      <strong>{overview.night_window_calls_count}</strong>
                    </span>
                    <Button
                      variant="ivory"
                      size="sm"
                      onClick={() => void loadCaseIntelligence(activeCase.id)}
                    >
                      Recalculate
                    </Button>
                  </div>
                </div>

                <div className="lg:col-span-7 p-4 rounded-md bg-ivory/70 border border-stone/35 space-y-2">
                  <h3 className="text-sm font-semibold text-obsidian">
                    24-Hour Call Distribution (UTC)
                  </h3>
                  <div className="flex items-end gap-1 h-24 pt-2">
                    {overview.hourly_activity.map((b) => {
                      const pct = Math.round((b.call_count / maxHourCalls) * 100);
                      return (
                        <div
                          key={b.hour}
                          className="flex-1 flex flex-col items-center gap-1"
                          title={`Hour ${b.hour}:00 — ${b.call_count} call(s)`}
                        >
                          <div className="w-full bg-white border border-stone/25 h-16 flex items-end">
                            <div
                              className="w-full bg-[#672323]"
                              style={{ height: `${pct}%` }}
                            />
                          </div>
                          <span className="text-[9px] font-mono text-obsidian/70">
                            {b.hour}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Top Contacts & Identities */}
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-obsidian">
                  Top Contacts &amp; Communication Frequency
                </h3>
                {overview.top_contacts.length === 0 ? (
                  <p className="text-xs text-obsidian/65 italic">
                    No CDR records parsed yet to rank communication frequency.
                  </p>
                ) : (
                  <div className="overflow-x-auto border border-stone/35 rounded-sm bg-white">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-stone/30 bg-ivory/50 text-[11px] font-mono text-obsidian/75">
                          <th className="py-2 px-3">Number</th>
                          <th className="py-2 px-3">Identity Status</th>
                          <th className="py-2 px-3">Total (In/Out)</th>
                          <th className="py-2 px-3">Duration (s)</th>
                          <th className="py-2 px-3">Night Calls</th>
                          <th className="py-2 px-3">Source Citation</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-stone/20">
                        {overview.top_contacts.map((c) => (
                          <tr key={c.phone_number}>
                            <td className="py-2 px-3 font-mono font-semibold text-obsidian">
                              {c.phone_number}
                            </td>
                            <td className="py-2 px-3">
                              {c.identity_status === "caf_linked" ? (
                                <Badge tone="accent">
                                  CAF: {c.subscriber_name ?? "Linked"}
                                </Badge>
                              ) : (
                                <Badge tone="neutral">UNVERIFIED</Badge>
                              )}
                            </td>
                            <td className="py-2 px-3 font-mono">
                              {c.total_calls} ({c.incoming_calls} in / {c.outgoing_calls} out)
                            </td>
                            <td className="py-2 px-3 font-mono">{c.total_duration_seconds}s</td>
                            <td className="py-2 px-3 font-mono">{c.night_calls_count}</td>
                            <td className="py-2 px-3 font-mono text-[11px] text-crimson">
                              {c.sample_citations[0]?.raw_reference ?? "—"}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* Correlations & Repeated Identifiers */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="p-4 rounded-md bg-ivory/70 border border-stone/35 space-y-2.5">
                  <h3 className="text-sm font-semibold text-obsidian">
                    Cross-Record Correlations ({overview.correlations.length})
                  </h3>
                  {overview.correlations.length === 0 ? (
                    <p className="text-xs text-obsidian/65 italic">
                      No cross-record timing or financial correlations detected in current evidence.
                    </p>
                  ) : (
                    <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                      {overview.correlations.map((corr, i) => (
                        <div
                          key={i}
                          className="p-3 rounded-sm bg-white border border-stone/35 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-obsidian">{corr.title}</span>
                            <Badge tone="ivory" mono>
                              {corr.classification.toUpperCase()}
                            </Badge>
                          </div>
                          <p className="text-obsidian/80">{corr.description}</p>
                          <p className="text-[11px] text-obsidian/65 italic">{corr.confidence_note}</p>
                          <p className="text-[11px] font-mono text-crimson">
                            Sources: {corr.citations.map((ct) => ct.raw_reference).join(" ↔ ")}
                          </p>
                          {(() => {
                            const corrKey = `correlation:${corr.correlation_type}:${i}`;
                            const existingVer = verifications.find((v) => v.target_key === corrKey);
                            return (
                              <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-stone/25">
                                <Badge
                                  tone={
                                    existingVer?.status === "verified"
                                      ? "accent"
                                      : existingVer?.status === "rejected"
                                        ? "critical"
                                        : "warning"
                                  }
                                  mono
                                >
                                  {existingVer
                                    ? `OFFICER: ${existingVer.status.toUpperCase()}`
                                    : "PENDING VERIFICATION"}
                                </Badge>
                                <div className="flex items-center gap-1.5">
                                  <button
                                    type="button"
                                    disabled={isSavingVerification}
                                    onClick={() =>
                                      void handleVerifyFinding({
                                        targetKey: corrKey,
                                        targetKind: "correlation",
                                        targetLabel: corr.title,
                                        status: "verified",
                                        sources: corr.citations,
                                      })
                                    }
                                    className="px-2 py-0.5 rounded-sm bg-crimson text-ivory text-[11px] hover:bg-crimson/90 disabled:opacity-50"
                                  >
                                    Verify
                                  </button>
                                  <button
                                    type="button"
                                    disabled={isSavingVerification}
                                    onClick={() =>
                                      void handleVerifyFinding({
                                        targetKey: corrKey,
                                        targetKind: "correlation",
                                        targetLabel: corr.title,
                                        status: "rejected",
                                        sources: corr.citations,
                                      })
                                    }
                                    className="px-2 py-0.5 rounded-sm bg-ivory border border-stone/45 text-obsidian text-[11px] hover:bg-white disabled:opacity-50"
                                  >
                                    Reject
                                  </button>
                                </div>
                              </div>
                            );
                          })()}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div className="p-4 rounded-md bg-ivory/70 border border-stone/35 space-y-2.5">
                  <h3 className="text-sm font-semibold text-obsidian">
                    Repeated Numbers, Devices, IPs &amp; Accounts
                  </h3>
                  {overview.repeated_identifiers.length === 0 ? (
                    <p className="text-xs text-obsidian/65 italic">
                      No repeated identifiers flagged yet.
                    </p>
                  ) : (
                    <div className="space-y-2 max-h-64 overflow-y-auto pr-1">
                      {overview.repeated_identifiers.map((idItem, i) => (
                        <div
                          key={i}
                          className="p-3 rounded-sm bg-white border border-stone/35 text-xs space-y-1"
                        >
                          <div className="flex items-center justify-between font-mono">
                            <span className="font-semibold text-obsidian">
                              [{idItem.identifier_type.toUpperCase()}] {idItem.value}
                            </span>
                            <Badge tone="ivory" mono>
                              {idItem.occurrence_count}x
                            </Badge>
                          </div>
                          {idItem.ambiguity_warning && (
                            <p className="text-[11px] text-crimson flex items-start gap-1">
                              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                              <span>{idItem.ambiguity_warning}</span>
                            </p>
                          )}
                          <p className="text-[11px] font-mono text-obsidian/70">
                            Ref: {idItem.sample_citations.map((s) => s.raw_reference).join(", ")}
                          </p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: UNIFIED CHRONOLOGICAL EVIDENCE TIMELINE (FR-8) */}
          {activeTab === "timeline" && (
            <div className="space-y-4">
              <div className="p-4 rounded-md bg-ivory/75 border border-stone/35 flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold text-obsidian">Source Filters:</span>
                  {(["cdr", "ipdr", "bank"] as TimelineEvidenceType[]).map((src) => {
                    const active =
                      timelineSources.length === 0 || timelineSources.includes(src);
                    return (
                      <button
                        key={src}
                        type="button"
                        onClick={() => handleToggleTimelineSource(src)}
                        className={`px-2.5 py-1 rounded-sm font-mono text-[11px] border transition-colors ${
                          active
                            ? "bg-obsidian text-ivory border-obsidian"
                            : "bg-white text-obsidian/70 border-stone/40 hover:border-obsidian"
                        }`}
                      >
                        {src.toUpperCase()}
                      </button>
                    );
                  })}
                  {timelineSources.length > 0 && (
                    <button
                      type="button"
                      onClick={() => setTimelineSources([])}
                      className="text-[11px] underline text-crimson ml-1"
                    >
                      All Types
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <label className="inline-flex items-center gap-1.5 text-obsidian/80">
                    <input
                      type="checkbox"
                      checked={showUndatedTimeline}
                      onChange={(e) => setShowUndatedTimeline(e.target.checked)}
                    />
                    <span>Show undated records</span>
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setTimelineSort((prev) => (prev === "asc" ? "desc" : "asc"))
                    }
                    className="px-2.5 py-1 rounded-sm bg-white border border-stone/40 font-mono text-[11px] text-obsidian hover:border-obsidian"
                  >
                    Order: {timelineSort === "asc" ? "Oldest → Newest" : "Newest → Oldest"}
                  </button>
                </div>
              </div>

              {isLoadingTimeline && !timeline ? (
                <p className="text-xs text-obsidian/65 p-4">
                  Loading unified evidence timeline...
                </p>
              ) : timeline ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="p-3 rounded-md bg-ivory/80 border border-stone/35">
                      <p className="text-[11px] uppercase tracking-wide text-obsidian/65">
                        Total Matching Records
                      </p>
                      <p className="text-xl font-bold font-mono text-obsidian">
                        {timeline.total_events}
                      </p>
                    </div>
                    <div className="p-3 rounded-md bg-ivory/80 border border-stone/35">
                      <p className="text-[11px] uppercase tracking-wide text-obsidian/65">
                        Chronological Dated Events
                      </p>
                      <p className="text-xl font-bold font-mono text-obsidian">
                        {timeline.total_dated_events}
                      </p>
                    </div>
                    <div className="p-3 rounded-md bg-ivory/80 border border-stone/35">
                      <p className="text-[11px] uppercase tracking-wide text-obsidian/65">
                        Missing / Unparsed Timestamps
                      </p>
                      <p className="text-xl font-bold font-mono text-crimson">
                        {timeline.total_undated_events}
                      </p>
                    </div>
                  </div>

                  {timeline.missing_timestamp_notice && (
                    <AlertBanner
                      tone="warning"
                      title="Unparsed or Missing Timestamps Disclosed"
                      message={timeline.missing_timestamp_notice}
                    />
                  )}

                  {timeline.events.length === 0 && timeline.undated_events.length === 0 ? (
                    <EmptyState
                      surface="ivory"
                      title="No Evidence Events for Selected Filters"
                      description="Process CDR, IPDR, or Bank Statement evidence files for this case to build a unified chronological timeline."
                    />
                  ) : (
                    <>
                      {timeline.events.length > 0 && (
                        <div className="space-y-2.5">
                          <h3 className="text-sm font-semibold text-obsidian">
                            Chronological Event Sequence ({timeline.crime_number})
                          </h3>
                          <ol className="border-l-2 border-champagne pl-4 space-y-3 ml-2">
                            {timeline.events.map((ev) => {
                              const accentBorder =
                                ev.evidence_type === "bank"
                                  ? "border-l-burgundy"
                                  : ev.evidence_type === "ipdr"
                                    ? "border-l-champagne"
                                    : "border-l-obsidian";
                              return (
                                <li
                                  key={ev.event_id}
                                  className={`relative p-3.5 rounded-sm bg-paper border border-stone/35 border-l-4 ${accentBorder} shadow-sm space-y-1.5`}
                                >
                                <span
                                  aria-hidden="true"
                                  className="absolute -left-[23px] top-4 h-2.5 w-2.5 rounded-full bg-champagne border-2 border-ivory"
                                />
                                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                                  <div className="flex items-center gap-2">
                                    <Badge
                                      tone={
                                        ev.evidence_type === "bank"
                                          ? "accent"
                                          : ev.evidence_type === "ipdr"
                                          ? "ivory"
                                          : "neutral"
                                      }
                                      mono
                                    >
                                      {ev.evidence_type.toUpperCase()}
                                    </Badge>
                                    <span className="font-semibold text-obsidian">
                                      {ev.event_timestamp
                                        ? new Date(ev.event_timestamp).toISOString().replace("T", " ").replace(".000Z", " UTC")
                                        : "Timestamp unavailable"}
                                    </span>
                                  </div>
                                  <span className="text-obsidian/65">
                                    Case {ev.crime_number} &middot; File: {ev.filename}
                                  </span>
                                </div>
                                <p className="text-xs font-semibold text-obsidian">
                                  {ev.title}
                                </p>
                                <p className="text-xs text-obsidian/80">{ev.summary}</p>
                                <p className="text-[11px] font-mono text-crimson">
                                  Source: {ev.raw_reference}
                                  {ev.sha256_prefix ? ` (SHA-256 ${ev.sha256_prefix}...)` : ""}
                                </p>
                                </li>
                              );
                            })}
                          </ol>
                        </div>
                      )}

                      {showUndatedTimeline && timeline.undated_events.length > 0 && (
                        <div className="space-y-2.5 pt-2">
                          <h3 className="text-sm font-semibold text-crimson flex items-center gap-1.5">
                            <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                            Undated / Unparsed Timestamp Records ({timeline.total_undated_events})
                          </h3>
                          <div className="space-y-2">
                            {timeline.undated_events.map((ev) => (
                              <div
                                key={ev.event_id}
                                className="p-3 rounded-sm bg-ivory/80 border border-crimson/35 text-xs space-y-1"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                                  <div className="flex items-center gap-2">
                                    <Badge tone="critical" mono>
                                      {ev.evidence_type.toUpperCase()} · UNDATED
                                    </Badge>
                                    <span className="text-obsidian/80">
                                      Raw timestamp:{" "}
                                      {ev.timestamp_raw ? `"${ev.timestamp_raw}"` : "missing"}
                                    </span>
                                  </div>
                                  <span className="text-obsidian/65">
                                    {ev.crime_number} &middot; {ev.filename}
                                  </span>
                                </div>
                                <p className="font-semibold text-obsidian">{ev.title}</p>
                                <p className="text-obsidian/80">{ev.summary}</p>
                                <p className="text-[11px] font-mono text-crimson">
                                  Source: {ev.raw_reference}
                                </p>
                              </div>
                            ))}
                          </div>
                        </div>
                      )}
                    </>
                  )}
                </div>
              ) : null}
            </div>
          )}

          {/* TAB 3: RELATIONSHIP GRAPH */}
          {activeTab === "graph" && (
            <RelationshipGraphPanel
              graph={graph}
              isLoading={isLoadingGraph}
              selectedNodeTypes={selectedNodeTypes}
              classificationFilter={classificationFilter}
              minWeight={minWeight}
              searchQuery={graphSearch}
              verifications={verifications}
              isSavingVerification={isSavingVerification}
              onToggleNodeType={handleToggleNodeType}
              onChangeClassification={setClassificationFilter}
              onChangeMinWeight={setMinWeight}
              onChangeSearch={setGraphSearch}
              onApplyFilters={() => void loadGraph(activeCase.id)}
              onVerifyFinding={(p) => void handleVerifyFinding(p)}
              onOpenEvidence={
                onOpenEvidence ? () => onOpenEvidence(activeCase.id) : undefined
              }
            />
          )}

          {/* TAB 3: GROUNDED INVESTIGATION CHAT (FR-7) */}
          {activeTab === "chat" && (
            <div className="space-y-4">
              {chatError && (
                <AlertBanner tone="critical" title="Investigation Chat Error" message={chatError} />
              )}

              {/* Quick Bilingual Prompts */}
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-mono text-obsidian/65">
                  Sample Queries:
                </span>
                {[
                  "Show calls made between 10 PM and 5 AM.",
                  "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?",
                  "Find transactions occurring shortly after calls.",
                  "இந்த case-ல் என்ன information missing ஆக உள்ளது?",
                ].map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => void handleSendChat(undefined, q)}
                    className="px-2.5 py-1 rounded-sm bg-ivory border border-stone/40 text-[11px] text-obsidian hover:border-obsidian"
                  >
                    {q}
                  </button>
                ))}
              </div>

              {/* Conversation History */}
              <div className="border border-stone/40 rounded-md bg-ivory/60 p-4 max-h-96 overflow-y-auto space-y-3">
                {chatHistory.length === 0 ? (
                  <p className="text-xs text-obsidian/65 italic text-center py-6">
                    No messages yet in {activeCase.crime_number}. Ask a question in Tamil, English, or mixed Tamil-English grounded in this case's evidence.
                  </p>
                ) : (
                  chatHistory.map((msg) => (
                    <div
                      key={msg.id}
                      className={`p-3 rounded-md border text-xs space-y-1.5 ${
                        msg.role === "user"
                          ? "bg-obsidian text-ivory border-obsidian ml-8"
                          : "bg-white text-obsidian border-stone/40 mr-8"
                      }`}
                    >
                      <div className="flex items-center justify-between text-[10px] font-mono opacity-75">
                        <span>
                          {msg.role.toUpperCase()} • {msg.language.toUpperCase()}
                        </span>
                        <span>{new Date(msg.created_at).toLocaleString()}</span>
                      </div>
                      <pre className="whitespace-pre-wrap font-sans leading-relaxed">
                        {msg.content}
                      </pre>
                      {msg.source_refs_json && msg.source_refs_json.length > 0 && (
                        <div className="pt-1.5 border-t border-stone/25 flex flex-wrap gap-1.5">
                          {msg.source_refs_json.slice(0, 6).map((ref, idx) => {
                            const isOcr = Boolean(ref.is_ocr);
                            const conf =
                              ref.ocr_confidence != null
                                ? `${Number(ref.ocr_confidence).toFixed(0)}%`
                                : "unknown";
                            const revStatus = ref.ocr_review_status
                              ? String(ref.ocr_review_status)
                              : "";
                            return (
                              <Badge
                                key={idx}
                                tone={ref.low_confidence_ocr && revStatus === "pending_review" ? "critical" : "ivory"}
                                mono
                              >
                                {String(ref.raw_reference ?? "source")}
                                {isOcr ? ` · OCR ${conf}${revStatus ? ` (${revStatus})` : ""}` : ""}
                              </Badge>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>

              {latestChatReply?.prompt_injection_blocked && (
                <div className="p-3 rounded-sm bg-[#2A1515]/10 border border-crimson text-xs text-crimson flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 shrink-0" />
                  <span>
                    Adversarial instruction text inside input/evidence was neutralized cleanly without altering system behavior or SQL execution.
                  </span>
                </div>
              )}

              {latestChatReply?.legal_assistance && (
                <div
                  data-testid="legal-assistance-panel"
                  className="p-4 rounded-md bg-white border border-stone/45 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Scale className="h-4 w-4 text-crimson" aria-hidden="true" />
                      <h3 className="text-sm font-semibold text-obsidian">
                        Advisory Legal Reference (Verified Local Corpus)
                      </h3>
                    </div>
                    <Badge
                      tone={
                        latestChatReply.legal_assistance.refusal_or_verification_required
                          ? "critical"
                          : "ivory"
                      }
                      mono
                    >
                      {latestChatReply.legal_assistance.refusal_or_verification_required
                        ? "VERIFICATION REQUIRED"
                        : `${latestChatReply.legal_assistance.legal_provisions.length} VERIFIED PROVISION(S)`}
                    </Badge>
                  </div>

                  <AlertBanner
                    tone="warning"
                    title="Advisory Legal Notice — Non-Binding"
                    message={latestChatReply.legal_assistance.mandatory_disclaimer}
                  />

                  {latestChatReply.legal_assistance.refusal_or_verification_required && (
                    <AlertBanner
                      tone="critical"
                      title="Unverified or Missing Statutory Reference"
                      message={
                        latestChatReply.legal_assistance.unverified_or_missing_sections.length > 0
                          ? `Not verified in local statutory corpus: ${latestChatReply.legal_assistance.unverified_or_missing_sections.join(", ")}. Verify directly against official Gazette / India Code texts.`
                          : "Local verified statutory corpus is unavailable or failed integrity verification."
                      }
                    />
                  )}

                  {latestChatReply.legal_assistance.legal_provisions.length > 0 && (
                    <div className="space-y-2.5">
                      {latestChatReply.legal_assistance.legal_provisions.map((prov, idx) => (
                        <div
                          key={`${prov.statute_code}-${prov.section_number}-${idx}`}
                          className="p-3 rounded-sm bg-ivory/70 border border-stone/35 text-xs space-y-1.5"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-obsidian">
                              {prov.section_reference} — {prov.section_title}
                            </span>
                            <Badge tone="ivory" mono>
                              {prov.statute_code} · Effective {prov.effective_date}
                            </Badge>
                          </div>
                          <p className="text-[11px] font-mono text-obsidian/70">
                            {prov.statute_title} ({prov.act_number}) · {prov.issuing_authority} · Version {prov.publication_version_date}
                          </p>
                          <p className="text-obsidian/85 leading-relaxed">
                            {prov.verified_provision_text}
                          </p>
                          {prov.legacy_equivalents.length > 0 && (
                            <p className="text-[11px] text-obsidian/80">
                              <span className="font-semibold">Legacy Equivalents:</span>{" "}
                              {prov.legacy_equivalents.join("; ")}
                            </p>
                          )}
                          {prov.transition_explanation && (
                            <p className="text-[11px] text-obsidian/75 italic">
                              {prov.transition_explanation}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}

                  {(latestChatReply.legal_assistance.possible_relevance.length > 0 ||
                    latestChatReply.legal_assistance.missing_information.length > 0) && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      {latestChatReply.legal_assistance.possible_relevance.length > 0 && (
                        <div className="p-3 rounded-sm bg-ivory/60 border border-stone/30 space-y-1">
                          <p className="font-semibold text-obsidian">
                            Possible Evidence Relevance (Advisory)
                          </p>
                          <ul className="list-disc pl-4 space-y-1 text-obsidian/80">
                            {latestChatReply.legal_assistance.possible_relevance.map((item, i) => (
                              <li key={i}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                      {latestChatReply.legal_assistance.missing_information.length > 0 && (
                        <div className="p-3 rounded-sm bg-ivory/60 border border-stone/30 space-y-1">
                          <p className="font-semibold text-obsidian">
                            Missing Information / Gaps
                          </p>
                          <ul className="list-disc pl-4 space-y-1 text-obsidian/80">
                            {latestChatReply.legal_assistance.missing_information.map((item, i) => (
                              <li key={i}>{item}</li>
                            ))}
                          </ul>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              <form onSubmit={(e) => void handleSendChat(e)} className="space-y-2.5">
                <div className="flex flex-wrap gap-2">
                  <select
                    aria-label="Chat language"
                    value={chatLang}
                    onChange={(e) =>
                      setChatLang(e.target.value as "auto" | "en" | "ta" | "mixed")
                    }
                    className="h-10 px-3 text-xs bg-white border border-stone/45 rounded-sm text-obsidian"
                  >
                    <option value="auto">Auto (TA / EN / Mixed)</option>
                    <option value="en">English</option>
                    <option value="ta">Tamil (தமிழ்)</option>
                    <option value="mixed">Tamil-English</option>
                  </select>
                  <input
                    type="text"
                    aria-label="Ask investigation question"
                    placeholder="Ask in Tamil, English, or Tamil-English about this case's evidence..."
                    value={chatQuestion}
                    onChange={(e) => setChatQuestion(e.target.value)}
                    className="flex-1 min-w-[260px] h-10 px-3 text-xs bg-white border border-stone/45 rounded-sm text-obsidian"
                  />
                  <Button
                    type="submit"
                    variant="danger"
                    size="md"
                    isLoading={isSendingChat}
                    leftIcon={<Send className="h-3.5 w-3.5" aria-hidden="true" />}
                    className="bg-[#672323] hover:bg-[#531B1B]"
                  >
                    Ask Assistant
                  </Button>
                </div>

                <label className="inline-flex items-center gap-2 text-[11px] text-obsidian/75">
                  <input
                    type="checkbox"
                    checked={requireLlm}
                    onChange={(e) => setRequireLlm(e.target.checked)}
                  />
                  <span>
                    Require local GGUF LLM narrative synthesis (fails with explicit diagnostic if model weights/runtime are not installed)
                  </span>
                </label>
              </form>
            </div>
          )}

          {/* TAB 4: INVESTIGATION GUIDANCE & SUMMARY (FR-9) */}
          {activeTab === "guidance" && guidance && (
            <div className="space-y-4">
              <AlertBanner
                tone="info"
                title="Investigation Support Disclaimer"
                message={guidance.disclaimer}
              />

              <div className="p-4 rounded-md bg-ivory/80 border border-stone/40 space-y-1.5">
                <h3 className="text-sm font-semibold text-obsidian">
                  Evidence-Backed Executive Summary
                </h3>
                <p className="text-xs text-obsidian/85 leading-relaxed">
                  {guidance.executive_summary}
                </p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="space-y-2.5">
                  <h3 className="text-sm font-semibold text-obsidian">
                    Key Findings &amp; Supporting Sources
                  </h3>
                  {guidance.key_findings.map((f, idx) => (
                    <div
                      key={idx}
                      className="p-3 rounded-sm bg-white border border-stone/35 text-xs space-y-1"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-obsidian">{f.title}</span>
                        <Badge
                          tone={
                            f.category === "direct_evidence"
                              ? "accent"
                              : f.category === "data_gap"
                              ? "critical"
                              : "ivory"
                          }
                          mono
                        >
                          {f.category.toUpperCase()}
                        </Badge>
                      </div>
                      <p className="text-obsidian/80">{f.detail}</p>
                      {f.citations.length > 0 && (
                        <p className="text-[11px] font-mono text-crimson">
                          Sources: {f.citations.map((c) => c.raw_reference).join(", ")}
                        </p>
                      )}
                    </div>
                  ))}
                </div>

                <div className="space-y-4">
                  <div className="p-4 rounded-md bg-ivory/75 border border-stone/35 space-y-2">
                    <h3 className="text-sm font-semibold text-obsidian">
                      Recommended Investigative Next Steps
                    </h3>
                    <ul className="list-disc pl-5 text-xs text-obsidian/85 space-y-1.5">
                      {guidance.next_steps.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="p-4 rounded-md bg-ivory/75 border border-stone/35 space-y-2">
                    <h3 className="text-sm font-semibold text-obsidian">
                      Officer Verification Decisions ({verifications.length})
                    </h3>
                    {verifications.length === 0 ? (
                      <p className="text-xs text-obsidian/70">
                        No findings verified or rejected yet. Select any entity or edge in the Relationship Graph or correlation card to record your verification decision.
                      </p>
                    ) : (
                      <div className="space-y-1.5">
                        {verifications.map((v) => (
                          <div
                            key={v.id}
                            className="p-2.5 rounded-sm bg-white border border-stone/35 text-xs flex items-center justify-between gap-2"
                          >
                            <div>
                              <p className="font-semibold text-obsidian">{v.target_label}</p>
                              <p className="text-[11px] text-obsidian/65">
                                {v.verified_by_name} &bull; {new Date(v.verified_at).toLocaleString()}
                                {v.notes ? ` • "${v.notes}"` : ""}
                              </p>
                            </div>
                            <Badge
                              tone={
                                v.status === "verified"
                                  ? "accent"
                                  : v.status === "rejected"
                                    ? "critical"
                                    : "warning"
                              }
                              mono
                            >
                              {v.status.toUpperCase()}
                            </Badge>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="p-4 rounded-md bg-ivory/75 border border-stone/35 space-y-2">
                    <h3 className="text-sm font-semibold text-obsidian">
                      Suggested Follow-Up Questions
                    </h3>
                    <div className="space-y-1.5">
                      {guidance.suggested_questions.map((sq, i) => (
                        <button
                          key={i}
                          type="button"
                          onClick={() => {
                            setActiveTab("chat");
                            void handleSendChat(undefined, sq.question);
                          }}
                          className="w-full text-left p-2.5 rounded-sm bg-white border border-stone/35 hover:border-obsidian text-xs flex items-center justify-between gap-2"
                        >
                          <span>{sq.question}</span>
                          <Badge tone="ivory" mono>
                            {sq.language.toUpperCase()}
                          </Badge>
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          )}
        </section>
      )}
    </div>
  );
};
