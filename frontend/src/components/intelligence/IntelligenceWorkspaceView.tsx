import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Briefcase,
  Check,
  ChevronDown,
  ChevronUp,
  Clock,
  Compass,
  Copy,
  FileSearch,
  GitFork,
  MessageSquare,
  RefreshCw,
  Scale,
  Send,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { AlertBanner, Badge, Button, EmptyState } from "../ui";
import {
  fetchCaseMemory,
  fetchCases,
  fetchEvidenceTimelineApi,
  fetchFindingVerificationsApi,
  fetchIntelligenceOverviewApi,
  fetchInvestigationGuidanceApi,
  fetchInvestigationLeadsApi,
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
  InvestigationLeadsResponse,
  RelationshipGraphResponse,
  SourceCitationItem,
  TimelineEvidenceType,
} from "../../types/intelligence";
import { RelationshipGraphPanel } from "./RelationshipGraphPanel";

export type IntelligenceTab = "leads" | "analysis" | "timeline" | "graph" | "chat" | "guidance";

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

  // Guidance (FR-9) & Investigation Leads Engine
  const [guidance, setGuidance] =
    useState<InvestigationGuidanceResponse | null>(null);
  const [leadsData, setLeadsData] =
    useState<InvestigationLeadsResponse | null>(null);

  // Grounded Chat & Case Assistant (FR-7, FR-11, FR-15)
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
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [selectedCitation, setSelectedCitation] = useState<Record<string, unknown> | null>(null);
  const [toolsExpanded, setToolsExpanded] = useState(false);
  const chatScrollRef = useRef<HTMLDivElement | null>(null);
  const isNearBottomRef = useRef(true);
  const [verifications, setVerifications] = useState<FindingVerificationItem[]>([]);
  const [isSavingVerification, setIsSavingVerification] = useState(false);

  useEffect(() => {
    const el = chatScrollRef.current;
    if (!el || !isNearBottomRef.current) return;
    el.scrollTop = el.scrollHeight;
  }, [chatHistory.length, isSendingChat]);

  const handleCopyMessage = async (msgId: string, content: string) => {
    try {
      await navigator.clipboard?.writeText(content);
      setCopiedMsgId(msgId);
      window.setTimeout(() => setCopiedMsgId((cur) => (cur === msgId ? null : cur)), 1800);
    } catch {
      // Ignore clipboard permissions in headless/restricted contexts
    }
  };

  const activeCaseReqRef = useRef(0);

  const loadCases = useCallback(async () => {
    setIsLoadingCases(true);
    setError(null);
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
      } else {
        setSelectedCaseId("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load cases.");
    } finally {
      setIsLoadingCases(false);
    }
  }, [initialCaseId, token]);

  const loadCaseIntelligence = useCallback(
    async (cid: string, reqId?: number) => {
      if (!cid) return;
      setIsLoadingData(true);
      setError(null);
      try {
        const [ovRes, guideRes, , memRes, verRes, leadsRes] = await Promise.all([
          fetchIntelligenceOverviewApi(token, cid, {
            startHour,
            endHour,
            windowMinutes,
          }),
          fetchInvestigationGuidanceApi(token, cid),
          fetchLocalModelStatusApi(token, cid).catch(() => null),
          fetchCaseMemory(token, cid),
          fetchFindingVerificationsApi(token, cid).catch(() => []),
          fetchInvestigationLeadsApi(token, cid).catch(() => null),
        ]);
        if (reqId !== undefined && activeCaseReqRef.current !== reqId) return;
        setOverview(ovRes);
        setGuidance(guideRes);
        setChatHistory(memRes.messages);
        setVerifications(verRes);
        setLeadsData(leadsRes);
      } catch (err) {
        if (reqId !== undefined && activeCaseReqRef.current !== reqId) return;
        setError(
          err instanceof Error
            ? err.message
            : "Failed to load case intelligence.",
        );
      } finally {
        if (reqId === undefined || activeCaseReqRef.current === reqId) {
          setIsLoadingData(false);
        }
      }
    },
    [endHour, startHour, token, windowMinutes],
  );

  const loadGraph = useCallback(
    async (cid: string, reqId?: number) => {
      if (!cid) return;
      setIsLoadingGraph(true);
      try {
        const gRes = await fetchRelationshipGraphApi(token, cid, {
          nodeTypes: selectedNodeTypes.length > 0 ? selectedNodeTypes : undefined,
          classification: classificationFilter,
          minWeight,
          q: graphSearch.trim() || undefined,
        });
        if (reqId !== undefined && activeCaseReqRef.current !== reqId) return;
        setGraph(gRes);
      } catch (err) {
        if (reqId !== undefined && activeCaseReqRef.current !== reqId) return;
        setError(
          err instanceof Error ? err.message : "Failed to load relationship graph.",
        );
      } finally {
        if (reqId === undefined || activeCaseReqRef.current === reqId) {
          setIsLoadingGraph(false);
        }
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
      setLeadsData((prev) => {
        if (!prev) return prev;
        const nextLeads = prev.leads.map((lead) =>
          lead.target_key === saved.target_key
            ? {
                ...lead,
                verification_status: saved.status,
                verification_notes: saved.notes,
                verified_by_name: saved.verified_by_name,
              }
            : lead,
        );
        return {
          ...prev,
          pending_review_count: nextLeads.filter((l) => l.verification_status === "pending").length,
          verified_count: nextLeads.filter((l) => l.verification_status === "verified").length,
          rejected_count: nextLeads.filter((l) => l.verification_status === "rejected").length,
          leads: nextLeads,
        };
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
    if (!selectedCaseId || !cases.some((c) => c.id === selectedCaseId)) return;
    const reqId = ++activeCaseReqRef.current;
    setLatestChatReply(null);
    setChatError(null);
    setError(null);
    void loadCaseIntelligence(selectedCaseId, reqId);
    void loadGraph(selectedCaseId, reqId);
    void loadTimeline(selectedCaseId);
  }, [cases, loadCaseIntelligence, loadGraph, loadTimeline, selectedCaseId]);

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
    setLastFailedQuestion(null);
    try {
      const reply = await sendInvestigationChatApi(token, selectedCaseId, {
        question: qText,
        language: chatLang,
        require_llm_narrative: requireLlm,
      });
      setLatestChatReply(reply);
      setChatQuestion("");
      isNearBottomRef.current = true;
      const updatedMem = await fetchCaseMemory(token, selectedCaseId);
      setChatHistory(updatedMem.messages);
    } catch (err) {
      setLastFailedQuestion(qText);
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
    <div className="space-y-6 cs-fade-in">
      {/* Header + Case Switcher */}
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="cs-eyebrow text-forensic-cyan">
            Intelligence &bull; Link Analysis &bull; Grounded Copilot
          </p>
          <h1 className="text-2xl sm:text-3xl font-bold tracking-tight text-white mt-1">
            Investigation Intelligence &amp; AI Copilot
          </h1>
          <p className="text-xs text-slate-400 mt-1 max-w-2xl">
            Case-isolated evidence correlations, entity relationship graphs, and
            Tamil/English grounded Q&amp;A. Indicators are investigative leads,
            never proof of guilt.
          </p>
        </div>

        {cases.length > 0 && (
          <div className="flex items-center gap-2 bg-navy-800/90 border border-slate-700/80 rounded-lg px-3 py-2 shadow-panel">
            <Briefcase className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />
            <label
              htmlFor="intel-case-select"
              className="text-xs font-medium text-slate-400"
            >
              Case:
            </label>
            <select
              id="intel-case-select"
              value={selectedCaseId}
              onChange={(e) => setSelectedCaseId(e.target.value)}
              className="text-xs font-mono font-semibold text-white bg-navy-800 max-w-[240px] sm:max-w-[340px] truncate focus:outline-none"
            >
              {cases.map((c) => (
                <option key={c.id} value={c.id} className="bg-navy-900 text-white">
                  {c.crime_number} — {c.title}
                </option>
              ))}
            </select>
          </div>
        )}
      </header>

      <div className="px-4 py-2 rounded-lg bg-navy-800/60 border border-slate-700/50 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-300">
        <span className="leading-relaxed">
          {latestChatReply?.model_metadata?.quota_exhausted
            ? "Free AI conversational limit temporarily reached. Showing verified case-record analysis — you can retry shortly."
            : "Results are generated using available case records and approved investigation tools. All findings require appropriate evidence review."}
        </span>
        {Boolean(latestChatReply?.model_metadata?.llm_used) && (
          <Badge tone="accent" mono>
            {latestChatReply?.model_metadata?.provider === "groq_free"
              ? "AI ASSISTANT (SYNTHETIC DEMO)"
              : "LOCAL AI ASSISTANT"}
          </Badge>
        )}
      </div>

      {error && <AlertBanner tone="critical" title="Intelligence Error" message={error} />}

      {isLoadingCases ? (
        <div className="cs-glass-card rounded-xl p-12 text-center text-xs font-mono text-forensic-cyan">
          Loading authorized cases...
        </div>
      ) : !activeCase ? (
        <EmptyState
          title="No Investigation Cases Found"
          description="Create a case and process evidence files before accessing case-scoped intelligence analysis."
          icon={<Bot className="h-6 w-6" />}
          action={
            <Button variant="primary" size="sm" onClick={onOpenCases}>
              Open Case Management
            </Button>
          }
        />
      ) : (
        <section className="cs-glass-card rounded-xl p-5 space-y-5">
          {/* Sub-navigation Tabs */}
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-3.5">
            <div className="flex flex-wrap gap-2">
              {(
                [
                  ["leads", `Investigation Leads${leadsData ? ` (${leadsData.total_leads})` : ""}`, ShieldAlert],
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
                  className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-semibold transition-all ${
                    activeTab === tabKey
                      ? "bg-forensic-blue text-white shadow-glow border border-forensic-blue-bright/70"
                      : "bg-navy-900/75 text-slate-300 border border-slate-700/70 hover:text-white hover:border-forensic-cyan/50"
                  }`}
                >
                  <IconComp className="h-3.5 w-3.5" />
                  <span>{label}</span>
                </button>
              ))}
            </div>

            <Button
              variant="secondary"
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

          {/* TAB 0: INVESTIGATION LEADS ENGINE */}
          {activeTab === "leads" && (
            <div className="space-y-4">
              {leadsData ? (
                <>
                  <AlertBanner
                    tone="info"
                    title="Evidence-Backed Investigation Leads"
                    message={leadsData.disclaimer}
                  />
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    <div className="p-3.5 rounded-lg bg-navy-900/80 border border-slate-700/60">
                      <span className="text-[10.5px] font-mono uppercase text-slate-400 block">Total Leads</span>
                      <strong className="text-2xl font-mono text-white">{leadsData.total_leads}</strong>
                    </div>
                    <div className="p-3.5 rounded-lg bg-navy-900/80 border border-red-500/35">
                      <span className="text-[10.5px] font-mono uppercase text-red-300 block">High Priority</span>
                      <strong className="text-2xl font-mono text-red-400">{leadsData.high_priority_count}</strong>
                    </div>
                    <div className="p-3.5 rounded-lg bg-navy-900/80 border border-amber-500/35">
                      <span className="text-[10.5px] font-mono uppercase text-amber-300 block">Pending Review</span>
                      <strong className="text-2xl font-mono text-amber-400">{leadsData.pending_review_count}</strong>
                    </div>
                    <div className="p-3.5 rounded-lg bg-navy-900/80 border border-emerald-500/35">
                      <span className="text-[10.5px] font-mono uppercase text-emerald-300 block">Verified</span>
                      <strong className="text-2xl font-mono text-emerald-400">{leadsData.verified_count}</strong>
                    </div>
                  </div>

                  {leadsData.leads.length === 0 ? (
                    <EmptyState
                      icon={<ShieldAlert className="h-5 w-5" />}
                      title="No Evidence-Backed Leads Yet"
                      description="Upload and process CDR, IPDR, CAF, or bank statement evidence to surface verifiable leads."
                    />
                  ) : (
                    <div className="space-y-3">
                      {leadsData.leads.map((lead) => (
                        <article
                          key={lead.lead_id}
                          className="p-4 rounded-xl bg-navy-900/85 border border-slate-700/65 space-y-3 text-xs"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="space-y-1">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <Badge
                                  tone={
                                    lead.severity === "high"
                                      ? "critical"
                                      : lead.severity === "medium"
                                        ? "warning"
                                        : "ivory"
                                  }
                                  mono
                                >
                                  {lead.severity.toUpperCase()} PRIORITY
                                </Badge>
                                <Badge tone="accent" mono>
                                  {lead.lead_type.replace(/_/g, " ").toUpperCase()}
                                </Badge>
                                <Badge
                                  tone={
                                    lead.verification_status === "verified"
                                      ? "accent"
                                      : lead.verification_status === "rejected"
                                        ? "critical"
                                        : "warning"
                                  }
                                  mono
                                >
                                  REVIEW: {lead.verification_status.toUpperCase()}
                                </Badge>
                              </div>
                              <h3 className="text-sm font-semibold text-white">
                                {lead.finding}
                              </h3>
                            </div>
                            <div className="flex items-center gap-1.5 shrink-0">
                              <button
                                type="button"
                                disabled={isSavingVerification}
                                onClick={() =>
                                  void handleVerifyFinding({
                                    targetKey: lead.target_key,
                                    targetKind: "lead",
                                    targetLabel: lead.finding,
                                    status: "verified",
                                    sources: lead.source_references,
                                  })
                                }
                                className="px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-500 text-white font-medium disabled:opacity-50"
                              >
                                Verify Lead
                              </button>
                              <button
                                type="button"
                                disabled={isSavingVerification}
                                onClick={() =>
                                  void handleVerifyFinding({
                                    targetKey: lead.target_key,
                                    targetKind: "lead",
                                    targetLabel: lead.finding,
                                    status: "rejected",
                                    sources: lead.source_references,
                                  })
                                }
                                className="px-3 py-1.5 rounded-md bg-navy-800 border border-slate-600 text-slate-200 hover:border-red-400 hover:text-red-300 disabled:opacity-50"
                              >
                                Reject
                              </button>
                            </div>
                          </div>

                          <div className="grid grid-cols-1 md:grid-cols-2 gap-3 pt-1">
                            <div className="p-3 rounded-lg bg-navy-950/75 border border-slate-800 space-y-1">
                              <p className="cs-eyebrow text-forensic-cyan">Why It Matters</p>
                              <p className="text-slate-200 leading-relaxed">{lead.why_it_matters}</p>
                            </div>
                            <div className="p-3 rounded-lg bg-navy-950/75 border border-slate-800 space-y-1">
                              <p className="cs-eyebrow text-amber-300">Suggested Next Action</p>
                              <p className="text-slate-200 leading-relaxed">{lead.suggested_next_action}</p>
                            </div>
                          </div>

                          {lead.supporting_records.length > 0 && (
                            <div className="space-y-1">
                              <p className="cs-eyebrow text-slate-400">Supporting Records &amp; Source References</p>
                              <ul className="space-y-1 font-mono text-[11px] text-forensic-cyan">
                                {lead.supporting_records.slice(0, 4).map((rec, idx) => (
                                  <li key={idx} className="break-all">&bull; {rec}</li>
                                ))}
                              </ul>
                            </div>
                          )}

                          <p className="text-[11px] text-slate-400 italic pt-1 border-t border-slate-800/80">
                            Confidence &amp; Limitations: {lead.confidence_and_limitations}
                            {lead.verified_by_name ? ` • Reviewed by ${lead.verified_by_name}` : ""}
                            {lead.verification_notes ? ` — "${lead.verification_notes}"` : ""}
                          </p>
                        </article>
                      ))}
                    </div>
                  )}
                </>
              ) : (
                <EmptyState
                  icon={<ShieldAlert className="h-5 w-5" />}
                  title="Loading Investigation Leads"
                  description="Analyzing processed evidence records to surface verifiable leads..."
                />
              )}
            </div>
          )}

          {/* TAB 1: STRUCTURED INTELLIGENCE ANALYSIS (FR-8) */}
          {activeTab === "analysis" && overview && (
            <div className="space-y-5">
              {/* Evidence Completeness Summary */}
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-3">
                {[
                  ["CDR Records", overview.completeness.cdr_count, "text-forensic-cyan"],
                  ["IPDR Sessions", overview.completeness.ipdr_count, "text-forensic-blue-bright"],
                  ["CAF Records", overview.completeness.caf_count, "text-emerald-400"],
                  ["Bank Txns", overview.completeness.bank_count, "text-amber-400"],
                  ["Doc Extracts", overview.completeness.document_extract_count, "text-purple-400"],
                ].map(([label, count, colorCls]) => (
                  <div
                    key={String(label)}
                    className="p-3.5 rounded-lg bg-navy-900/80 border border-slate-700/60"
                  >
                    <span className="text-[11px] font-mono uppercase text-slate-400 block">
                      {label}
                    </span>
                    <strong className={`text-2xl font-mono ${colorCls}`}>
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

              {/* Time-Window Filter & Hourly Activity Chart */}
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                <div className="lg:col-span-5 p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-3">
                  <h3 className="text-sm font-semibold text-white">
                    Configurable Window &amp; Night Activity
                  </h3>
                  <div className="grid grid-cols-3 gap-2 text-xs">
                    <div>
                      <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">
                        Start Hr
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={23}
                        value={startHour}
                        onChange={(e) => setStartHour(Number(e.target.value))}
                        className="w-full h-9 px-2.5 bg-navy-950 border border-slate-700 rounded-md font-mono text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">
                        End Hr
                      </label>
                      <input
                        type="number"
                        min={0}
                        max={23}
                        value={endHour}
                        onChange={(e) => setEndHour(Number(e.target.value))}
                        className="w-full h-9 px-2.5 bg-navy-950 border border-slate-700 rounded-md font-mono text-white"
                      />
                    </div>
                    <div>
                      <label className="block text-[10px] font-mono uppercase text-slate-400 mb-1">
                        Corr Win (m)
                      </label>
                      <input
                        type="number"
                        min={1}
                        max={240}
                        value={windowMinutes}
                        onChange={(e) => setWindowMinutes(Number(e.target.value))}
                        className="w-full h-9 px-2.5 bg-navy-950 border border-slate-700 rounded-md font-mono text-white"
                      />
                    </div>
                  </div>
                  <div className="flex items-center justify-between pt-2 border-t border-slate-800">
                    <span className="text-xs font-mono text-slate-300">
                      Window Calls ({startHour}:00–{endHour}:59):{" "}
                      <strong className="text-amber-300">
                        {overview.night_window_calls_count}
                      </strong>
                    </span>
                    <Button
                      variant="primary"
                      size="sm"
                      onClick={() => void loadCaseIntelligence(activeCase.id)}
                    >
                      Recalculate
                    </Button>
                  </div>
                </div>

                <div className="lg:col-span-7 p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-2">
                  <div className="flex items-center justify-between">
                    <h3 className="text-sm font-semibold text-white">
                      24-Hour Call Distribution (UTC)
                    </h3>
                    <span className="text-[10px] font-mono text-forensic-cyan">
                      INTERACTIVE HISTOGRAM
                    </span>
                  </div>
                  <div className="flex items-end gap-1 h-28 pt-3">
                    {overview.hourly_activity.map((b) => {
                      const pct = Math.round((b.call_count / maxHourCalls) * 100);
                      return (
                        <div
                          key={b.hour}
                          className="flex-1 flex flex-col items-center gap-1 group"
                          title={`Hour ${b.hour}:00 — ${b.call_count} call(s)`}
                        >
                          <div className="w-full bg-navy-950 border border-slate-800 rounded-t-sm h-20 flex items-end overflow-hidden">
                            <div
                              className="w-full rounded-t-sm bg-gradient-to-t from-forensic-blue to-forensic-cyan transition-all group-hover:from-amber-500 group-hover:to-amber-300"
                              style={{ height: `${pct}%` }}
                            />
                          </div>
                          <span className="text-[9px] font-mono text-slate-400">
                            {b.hour}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>

              {/* Top Contacts & Identities */}
              <div className="space-y-2.5">
                <h3 className="text-sm font-semibold text-white">
                  Top Contacts &amp; Communication Frequency
                </h3>
                {overview.top_contacts.length === 0 ? (
                  <p className="text-xs text-slate-400 italic">
                    No CDR records parsed yet to rank communication frequency.
                  </p>
                ) : (
                  <div className="overflow-x-auto border border-slate-700/60 rounded-xl bg-navy-900/75">
                    <table className="w-full text-left border-collapse text-xs">
                      <thead>
                        <tr className="border-b border-slate-700/70 bg-navy-950/60 text-[11px] font-mono text-slate-400 uppercase">
                          <th className="py-2.5 px-4">Number</th>
                          <th className="py-2.5 px-4">Identity Status</th>
                          <th className="py-2.5 px-4">Total (In/Out)</th>
                          <th className="py-2.5 px-4">Duration (s)</th>
                          <th className="py-2.5 px-4">Night Calls</th>
                          <th className="py-2.5 px-4">Source Citation</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {overview.top_contacts.map((c) => (
                          <tr
                            key={c.phone_number}
                            className="hover:bg-forensic-blue/10 transition-colors"
                          >
                            <td className="py-2.5 px-4 font-mono font-semibold text-white">
                              {c.phone_number}
                            </td>
                            <td className="py-2.5 px-4">
                              {c.identity_status === "caf_linked" ? (
                                <Badge tone="accent">
                                  CAF: {c.subscriber_name ?? "Linked"}
                                </Badge>
                              ) : (
                                <Badge tone="neutral">UNVERIFIED</Badge>
                              )}
                            </td>
                            <td className="py-2.5 px-4 font-mono text-slate-200">
                              {c.total_calls} ({c.incoming_calls} in / {c.outgoing_calls} out)
                            </td>
                            <td className="py-2.5 px-4 font-mono text-slate-300">
                              {c.total_duration_seconds}s
                            </td>
                            <td className="py-2.5 px-4 font-mono text-amber-300">
                              {c.night_calls_count}
                            </td>
                            <td className="py-2.5 px-4 font-mono text-[11px] text-forensic-cyan break-all min-w-[140px]">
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
                <div className="p-4 rounded-xl bg-navy-900/75 border border-slate-700/60 space-y-3">
                  <h3 className="text-sm font-semibold text-white">
                    Cross-Record Correlations ({overview.correlations.length})
                  </h3>
                  {overview.correlations.length === 0 ? (
                    <p className="text-xs text-slate-400 italic">
                      No cross-record timing or financial correlations detected
                      in current evidence.
                    </p>
                  ) : (
                    <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                      {overview.correlations.map((corr, i) => (
                        <div
                          key={i}
                          className="p-3.5 rounded-lg bg-navy-950/80 border border-slate-700/60 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-white">
                              {corr.title}
                            </span>
                            <Badge tone="accent" mono>
                              {corr.classification.toUpperCase()}
                            </Badge>
                          </div>
                          <p className="text-slate-300">{corr.description}</p>
                          <p className="text-[11px] text-slate-400 italic">
                            {corr.confidence_note}
                          </p>
                          <p className="text-[11px] font-mono text-forensic-cyan">
                            Sources:{" "}
                            {corr.citations.map((ct) => ct.raw_reference).join(" ↔ ")}
                          </p>
                          {(() => {
                            const corrKey = `correlation:${corr.correlation_type}:${i}`;
                            const existingVer = verifications.find(
                              (v) => v.target_key === corrKey,
                            );
                            return (
                              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-800">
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
                                    className="px-2.5 py-1 rounded-md bg-emerald-600 text-white text-[11px] font-medium hover:bg-emerald-500 disabled:opacity-50"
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
                                    className="px-2.5 py-1 rounded-md bg-navy-800 border border-slate-600 text-slate-200 text-[11px] hover:border-red-400 hover:text-red-300 disabled:opacity-50"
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

                <div className="p-4 rounded-xl bg-navy-900/75 border border-slate-700/60 space-y-3">
                  <h3 className="text-sm font-semibold text-white">
                    Repeated Numbers, Devices, IPs &amp; Accounts
                  </h3>
                  {overview.repeated_identifiers.length === 0 ? (
                    <p className="text-xs text-slate-400 italic">
                      No repeated identifiers flagged yet.
                    </p>
                  ) : (
                    <div className="space-y-2.5 max-h-72 overflow-y-auto pr-1">
                      {overview.repeated_identifiers.map((idItem, i) => (
                        <div
                          key={i}
                          className="p-3.5 rounded-lg bg-navy-950/80 border border-slate-700/60 text-xs space-y-1.5"
                        >
                          <div className="flex items-center justify-between font-mono">
                            <span className="font-semibold text-white">
                              [{idItem.identifier_type.toUpperCase()}] {idItem.value}
                            </span>
                            <Badge tone="accent" mono>
                              {idItem.occurrence_count}x
                            </Badge>
                          </div>
                          {idItem.ambiguity_warning && (
                            <p className="text-[11px] text-amber-300 flex items-start gap-1.5">
                              <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5 text-amber-400" />
                              <span>{idItem.ambiguity_warning}</span>
                            </p>
                          )}
                          <p className="text-[11px] font-mono text-slate-400">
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
              <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-semibold text-slate-200">Source Filters:</span>
                  {(["cdr", "ipdr", "bank"] as TimelineEvidenceType[]).map((src) => {
                    const active =
                      timelineSources.length === 0 || timelineSources.includes(src);
                    return (
                      <button
                        key={src}
                        type="button"
                        onClick={() => handleToggleTimelineSource(src)}
                        className={`px-3 py-1 rounded-md font-mono text-[11px] border transition-colors ${
                          active
                            ? "bg-forensic-blue text-white border-forensic-blue-bright shadow-glow"
                            : "bg-navy-950 text-slate-400 border-slate-700 hover:text-white"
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
                      className="text-[11px] underline text-forensic-cyan ml-1"
                    >
                      All Types
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-3 text-xs">
                  <label className="inline-flex items-center gap-1.5 text-slate-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={showUndatedTimeline}
                      onChange={(e) => setShowUndatedTimeline(e.target.checked)}
                      className="accent-forensic-blue"
                    />
                    <span>Show undated records</span>
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setTimelineSort((prev) => (prev === "asc" ? "desc" : "asc"))
                    }
                    className="px-3 py-1 rounded-md bg-navy-950 border border-slate-700 font-mono text-[11px] text-forensic-cyan hover:border-forensic-cyan"
                  >
                    Order: {timelineSort === "asc" ? "Oldest → Newest" : "Newest → Oldest"}
                  </button>
                </div>
              </div>

              {isLoadingTimeline && !timeline ? (
                <p className="text-xs font-mono text-forensic-cyan p-6 text-center">
                  Loading unified evidence timeline...
                </p>
              ) : timeline ? (
                <div className="space-y-4">
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60">
                      <p className="text-[11px] font-mono uppercase tracking-wide text-slate-400">
                        Total Matching Records
                      </p>
                      <p className="text-2xl font-bold font-mono text-white mt-1">
                        {timeline.total_events}
                      </p>
                    </div>
                    <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60">
                      <p className="text-[11px] font-mono uppercase tracking-wide text-slate-400">
                        Chronological Dated Events
                      </p>
                      <p className="text-2xl font-bold font-mono text-forensic-cyan mt-1">
                        {timeline.total_dated_events}
                      </p>
                    </div>
                    <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60">
                      <p className="text-[11px] font-mono uppercase tracking-wide text-slate-400">
                        Missing / Unparsed Timestamps
                      </p>
                      <p className="text-2xl font-bold font-mono text-amber-400 mt-1">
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
                      title="No Evidence Events for Selected Filters"
                      description="Process CDR, IPDR, or Bank Statement evidence files for this case to build a unified chronological timeline."
                    />
                  ) : (
                    <>
                      {timeline.events.length > 0 && (
                        <div className="space-y-3">
                          <h3 className="text-sm font-semibold text-white">
                            Chronological Event Sequence ({timeline.crime_number})
                          </h3>
                          <ol className="border-l-2 border-forensic-cyan/45 pl-5 space-y-3 ml-2">
                            {timeline.events.map((ev) => {
                              const accentBorder =
                                ev.evidence_type === "bank"
                                  ? "border-l-amber-400"
                                  : ev.evidence_type === "ipdr"
                                    ? "border-l-forensic-cyan"
                                    : "border-l-forensic-blue-bright";
                              const dotColor =
                                ev.evidence_type === "bank"
                                  ? "bg-amber-400 shadow-[0_0_8px_rgba(245,158,11,0.8)]"
                                  : ev.evidence_type === "ipdr"
                                    ? "bg-forensic-cyan shadow-[0_0_8px_rgba(34,211,238,0.8)]"
                                    : "bg-forensic-blue-bright shadow-[0_0_8px_rgba(59,130,246,0.8)]";
                              return (
                                <li
                                  key={ev.event_id}
                                  className={`relative p-4 rounded-lg bg-navy-900/85 border border-slate-700/60 border-l-4 ${accentBorder} shadow-panel space-y-1.5`}
                                >
                                  <span
                                    aria-hidden="true"
                                    className={`absolute -left-[27px] top-5 h-3 w-3 rounded-full border-2 border-navy-950 ${dotColor}`}
                                  />
                                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                                    <div className="flex items-center gap-2">
                                      <Badge
                                        tone={
                                          ev.evidence_type === "bank"
                                            ? "warning"
                                            : ev.evidence_type === "ipdr"
                                              ? "accent"
                                              : "ivory"
                                        }
                                        mono
                                      >
                                        {ev.evidence_type.toUpperCase()}
                                      </Badge>
                                      <span className="font-semibold text-white">
                                        {ev.event_timestamp
                                          ? new Date(ev.event_timestamp)
                                              .toISOString()
                                              .replace("T", " ")
                                              .replace(".000Z", " UTC")
                                          : "Timestamp unavailable"}
                                      </span>
                                    </div>
                                    <span className="text-slate-400">
                                      Case {ev.crime_number} &middot; File: {ev.filename}
                                    </span>
                                  </div>
                                  <p className="text-xs font-semibold text-white">
                                    {ev.title}
                                  </p>
                                  <p className="text-xs text-slate-300">{ev.summary}</p>
                                  <p className="text-[11px] font-mono text-forensic-cyan">
                                    Source: {ev.raw_reference}
                                    {ev.sha256_prefix
                                      ? ` (SHA-256 ${ev.sha256_prefix}...)`
                                      : ""}
                                  </p>
                                </li>
                              );
                            })}
                          </ol>
                        </div>
                      )}

                      {showUndatedTimeline && timeline.undated_events.length > 0 && (
                        <div className="space-y-2.5 pt-2">
                          <h3 className="text-sm font-semibold text-amber-300 flex items-center gap-1.5">
                            <AlertTriangle className="h-4 w-4 text-amber-400" aria-hidden="true" />
                            Undated / Unparsed Timestamp Records (
                            {timeline.total_undated_events})
                          </h3>
                          <div className="space-y-2">
                            {timeline.undated_events.map((ev) => (
                              <div
                                key={ev.event_id}
                                className="p-3.5 rounded-lg bg-amber-950/25 border border-amber-500/40 text-xs space-y-1"
                              >
                                <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                                  <div className="flex items-center gap-2">
                                    <Badge tone="critical" mono>
                                      {ev.evidence_type.toUpperCase()} · UNDATED
                                    </Badge>
                                    <span className="text-amber-200">
                                      Raw timestamp:{" "}
                                      {ev.timestamp_raw ? `"${ev.timestamp_raw}"` : "missing"}
                                    </span>
                                  </div>
                                  <span className="text-slate-400">
                                    {ev.crime_number} &middot; {ev.filename}
                                  </span>
                                </div>
                                <p className="font-semibold text-white">{ev.title}</p>
                                <p className="text-slate-300">{ev.summary}</p>
                                <p className="text-[11px] font-mono text-amber-300">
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

          {/* TAB 4: AI COPILOT / GROUNDED INVESTIGATION CHAT (FR-7) */}
          {activeTab === "chat" && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800/80">
                <div className="flex items-center gap-2.5">
                  <div className="h-8 w-8 rounded-lg bg-forensic-blue/20 border border-forensic-cyan/40 flex items-center justify-center text-forensic-cyan">
                    <Bot className="h-4 w-4" aria-hidden="true" />
                  </div>
                  <h2 className="text-sm font-bold text-white">AI Copilot</h2>
                  <Badge tone="warning" mono>
                    Beta
                  </Badge>
                </div>
                <span className="text-[11px] font-mono text-slate-400">
                  Grounded strictly in {activeCase.crime_number} evidence
                </span>
              </div>

              {chatError && (
                <div className="space-y-2">
                  <AlertBanner
                    tone="critical"
                    title="Investigation Chat Error"
                    message={chatError}
                  />
                  {lastFailedQuestion && (
                    <div className="flex justify-end">
                      <Button
                        type="button"
                        variant="secondary"
                        size="sm"
                        leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
                        onClick={() => void handleSendChat(undefined, lastFailedQuestion)}
                      >
                        Retry Last Question
                      </Button>
                    </div>
                  )}
                </div>
              )}

              {/* Quick Bilingual Prompts */}
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-[11px] font-mono text-slate-400">
                  Suggested:
                </span>
                {[
                  "Explain this complete investigation.",
                  "Find suspicious bank transactions.",
                  "Show calls made between 10 PM and 5 AM.",
                  "Find contradictions in the investigation.",
                  "What important evidence is still missing?",
                  "What should I investigate next, and why?",
                  "Summarise everything discussed so far.",
                  "இந்த முழு வழக்கையும் விளக்கு.",
                ].map((q) => (
                  <button
                    key={q}
                    type="button"
                    onClick={() => void handleSendChat(undefined, q)}
                    className="px-3 py-1.5 rounded-full bg-navy-900/90 border border-slate-700/80 text-[11px] text-slate-200 hover:border-forensic-cyan/70 hover:text-white transition-colors"
                  >
                    {q}
                  </button>
                ))}
              </div>

              {/* Conversation History */}
              <div
                ref={chatScrollRef}
                onScroll={(e) => {
                  const el = e.currentTarget;
                  isNearBottomRef.current =
                    el.scrollHeight - el.scrollTop - el.clientHeight < 120;
                }}
                className="border border-slate-700/60 rounded-xl bg-navy-950/75 p-4 max-h-[500px] overflow-y-auto space-y-3"
              >
                {chatHistory.length === 0 ? (
                  <div className="text-center py-8 space-y-2">
                    <div className="mx-auto h-10 w-10 rounded-xl bg-forensic-blue/15 border border-forensic-cyan/30 flex items-center justify-center text-forensic-cyan">
                      <Bot className="h-5 w-5" aria-hidden="true" />
                    </div>
                    <p className="text-xs text-slate-400 max-w-md mx-auto">
                      No messages yet in {activeCase.crime_number}. Ask a
                      question in Tamil, English, or mixed Tamil-English grounded
                      in this case's verified evidence.
                    </p>
                  </div>
                ) : (
                  chatHistory.map((msg) => (
                    <div
                      key={msg.id}
                      className={`p-3.5 rounded-xl border text-xs space-y-2 ${
                        msg.role === "user"
                          ? "bg-forensic-blue/25 text-white border-forensic-blue-bright/45 ml-8 sm:ml-16"
                          : "bg-navy-800/95 text-slate-100 border-slate-700/70 mr-8 sm:mr-16"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[10px] font-mono text-slate-400">
                        <span className={msg.role === "user" ? "text-cyan-200 font-semibold" : "text-forensic-cyan font-semibold"}>
                          {msg.role === "user" ? "OFFICER" : "COPILOT"} &bull; {msg.language.toUpperCase()}
                        </span>
                        <div className="flex items-center gap-2">
                          <span>{new Date(msg.created_at).toLocaleString()}</span>
                          {msg.role !== "user" && (
                            <button
                              type="button"
                              aria-label="Copy response"
                              onClick={() => void handleCopyMessage(msg.id, msg.content)}
                              className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-navy-900 border border-slate-700/70 text-slate-300 hover:text-white hover:border-forensic-cyan/60 transition-colors"
                            >
                              {copiedMsgId === msg.id ? (
                                <>
                                  <Check className="h-3 w-3 text-emerald-400" aria-hidden="true" />
                                  <span>Copied</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3 w-3" aria-hidden="true" />
                                  <span>Copy</span>
                                </>
                              )}
                            </button>
                          )}
                        </div>
                      </div>
                      <pre className="whitespace-pre-wrap break-words font-sans leading-relaxed text-[12.5px] overflow-x-hidden">
                        {msg.content}
                      </pre>
                      {msg.source_refs_json && msg.source_refs_json.length > 0 && (
                        <div className="pt-2 border-t border-slate-700/60 space-y-1.5">
                          <span className="text-[10px] font-mono uppercase tracking-wider text-slate-400">
                            Source References (click to inspect):
                          </span>
                          <div className="flex flex-wrap gap-1.5">
                            {msg.source_refs_json.slice(0, 8).map((ref, idx) => {
                              const isOcr = Boolean(ref.is_ocr);
                              const conf =
                                ref.ocr_confidence != null
                                  ? `${Number(ref.ocr_confidence).toFixed(0)}%`
                                  : "unknown";
                              const revStatus = ref.ocr_review_status
                                ? String(ref.ocr_review_status)
                                : "";
                              return (
                                <button
                                  key={idx}
                                  type="button"
                                  onClick={() => setSelectedCitation(ref as Record<string, unknown>)}
                                  className="text-left focus:outline-none focus-visible:ring-2 focus-visible:ring-forensic-cyan rounded"
                                >
                                  <Badge
                                    tone={
                                      ref.low_confidence_ocr && revStatus === "pending_review"
                                        ? "critical"
                                        : "accent"
                                    }
                                    mono
                                    className="break-all max-w-full cursor-pointer hover:border-forensic-cyan"
                                  >
                                    {String(ref.raw_reference ?? "source")}
                                    {isOcr
                                      ? ` · OCR ${conf}${revStatus ? ` (${revStatus})` : ""}`
                                      : ""}
                                  </Badge>
                                </button>
                              );
                            })}
                          </div>
                        </div>
                      )}
                    </div>
                  ))
                )}
                {isSendingChat && (
                  <div className="p-3 rounded-xl border border-forensic-cyan/30 bg-navy-900/90 text-xs text-slate-300 mr-8 sm:mr-16 flex items-center gap-2">
                    <RefreshCw className="h-3.5 w-3.5 text-forensic-cyan animate-spin" aria-hidden="true" />
                    <span>Running approved investigation tools and verifying citations...</span>
                  </div>
                )}
              </div>

              {selectedCitation && (
                <div
                  role="region"
                  aria-label="Evidence Source Inspector"
                  className="p-4 rounded-xl bg-navy-900 border border-forensic-cyan/45 text-xs space-y-2"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-forensic-cyan font-semibold">
                      <FileSearch className="h-4 w-4" aria-hidden="true" />
                      <span>Evidence Source Inspector</span>
                    </div>
                    <button
                      type="button"
                      aria-label="Close source inspector"
                      onClick={() => setSelectedCitation(null)}
                      className="text-slate-400 hover:text-white"
                    >
                      <X className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2 font-mono text-[11px]">
                    <div className="p-2 rounded bg-navy-950 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">FILE</span>
                      <span className="text-slate-100 break-all">{String(selectedCitation.filename ?? "Unavailable")}</span>
                    </div>
                    <div className="p-2 rounded bg-navy-950 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">CATEGORY / ROW</span>
                      <span className="text-forensic-cyan break-all">
                        {String(selectedCitation.record_type ?? "record").toUpperCase()} · {String(selectedCitation.raw_reference ?? "—")}
                      </span>
                    </div>
                    <div className="p-2 rounded bg-navy-950 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">SHA-256 PREFIX</span>
                      <span className="text-slate-200">{String(selectedCitation.sha256_prefix ?? "See Evidence Repository")}</span>
                    </div>
                  </div>
                  <p className="p-2.5 rounded bg-navy-950 border border-slate-800 text-slate-200 leading-relaxed">
                    {String(selectedCitation.excerpt ?? "No source excerpt available for this citation.")}
                  </p>
                </div>
              )}

              {latestChatReply?.tools_executed && latestChatReply.tools_executed.length > 0 && (
                <div className="rounded-lg bg-navy-900/90 border border-forensic-cyan/30 overflow-hidden text-[11px]">
                  <button
                    type="button"
                    onClick={() => setToolsExpanded((v) => !v)}
                    className="w-full px-3 py-2 flex items-center justify-between text-left hover:bg-navy-800/60 transition-colors"
                  >
                    <span className="cs-eyebrow text-forensic-cyan">
                      Approved Tools Executed ({latestChatReply.tools_executed.length})
                    </span>
                    <span className="inline-flex items-center gap-1 font-mono text-slate-400">
                      {toolsExpanded ? "Hide" : "Inspect"}
                      {toolsExpanded ? (
                        <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                      ) : (
                        <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                    </span>
                  </button>
                  {toolsExpanded && (
                    <div className="px-3 pb-3 pt-1 border-t border-slate-800 space-y-1.5">
                      {latestChatReply.tools_executed.map((t, idx) => (
                        <div
                          key={`${t.tool_name}-${idx}`}
                          className="p-2 rounded bg-navy-950/80 border border-slate-800 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1"
                        >
                          <div className="space-y-0.5 min-w-0">
                            <span className="font-mono font-semibold text-slate-100">{t.tool_name}</span>
                            {t.summary && (
                              <p className="text-slate-400 text-[11px]">{t.summary}</p>
                            )}
                          </div>
                          <Badge tone={t.status === "ok" ? "accent" : "warning"} mono className="shrink-0">
                            {t.status} · {t.citations_count} ref · {t.duration_ms}ms
                          </Badge>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {latestChatReply?.prompt_injection_blocked && (
                <div className="p-3 rounded-lg bg-red-950/40 border border-red-500/50 text-xs text-red-200 flex items-center gap-2">
                  <ShieldAlert className="h-4 w-4 shrink-0 text-red-400" />
                  <span>
                    Adversarial instruction text inside input/evidence was
                    neutralized cleanly without altering system behavior or SQL
                    execution.
                  </span>
                </div>
              )}

              {latestChatReply?.legal_assistance && (
                <div
                  data-testid="legal-assistance-panel"
                  className="p-4 rounded-xl bg-navy-900/90 border border-slate-700/70 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <Scale className="h-4 w-4 text-amber-400" aria-hidden="true" />
                      <h3 className="text-sm font-semibold text-white">
                        Advisory Legal Reference (Verified Local Corpus)
                      </h3>
                    </div>
                    <Badge
                      tone={
                        latestChatReply.legal_assistance
                          .refusal_or_verification_required
                          ? "critical"
                          : "accent"
                      }
                      mono
                    >
                      {latestChatReply.legal_assistance
                        .refusal_or_verification_required
                        ? "VERIFICATION REQUIRED"
                        : `${latestChatReply.legal_assistance.legal_provisions.length} VERIFIED PROVISION(S)`}
                    </Badge>
                  </div>

                  <AlertBanner
                    tone="warning"
                    title="Advisory Legal Notice — Non-Binding"
                    message={latestChatReply.legal_assistance.mandatory_disclaimer}
                  />

                  {latestChatReply.legal_assistance
                    .refusal_or_verification_required && (
                    <AlertBanner
                      tone="critical"
                      title="Unverified or Missing Statutory Reference"
                      message={
                        latestChatReply.legal_assistance
                          .unverified_or_missing_sections.length > 0
                          ? `Not verified in local statutory corpus: ${latestChatReply.legal_assistance.unverified_or_missing_sections.join(", ")}. Verify directly against official Gazette / India Code texts.`
                          : "Local verified statutory corpus is unavailable or failed integrity verification."
                      }
                    />
                  )}

                  {latestChatReply.legal_assistance.legal_provisions.length > 0 && (
                    <div className="space-y-2.5">
                      {latestChatReply.legal_assistance.legal_provisions.map(
                        (prov, idx) => (
                          <div
                            key={`${prov.statute_code}-${prov.section_number}-${idx}`}
                            className="p-3.5 rounded-lg bg-navy-950/80 border border-slate-700/60 text-xs space-y-1.5"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-white">
                                {prov.section_reference} — {prov.section_title}
                              </span>
                              <Badge tone="accent" mono>
                                {prov.statute_code} · Effective {prov.effective_date}
                              </Badge>
                            </div>
                            <p className="text-[11px] font-mono text-slate-400">
                              {prov.statute_title} ({prov.act_number}) ·{" "}
                              {prov.issuing_authority} · Version{" "}
                              {prov.publication_version_date}
                            </p>
                            <p className="text-slate-200 leading-relaxed">
                              {prov.verified_provision_text}
                            </p>
                            {prov.legacy_equivalents.length > 0 && (
                              <p className="text-[11px] text-amber-200">
                                <span className="font-semibold">
                                  Legacy Equivalents:
                                </span>{" "}
                                {prov.legacy_equivalents.join("; ")}
                              </p>
                            )}
                            {prov.transition_explanation && (
                              <p className="text-[11px] text-slate-400 italic">
                                {prov.transition_explanation}
                              </p>
                            )}
                          </div>
                        ),
                      )}
                    </div>
                  )}

                  {(latestChatReply.legal_assistance.possible_relevance.length > 0 ||
                    latestChatReply.legal_assistance.missing_information.length >
                      0) && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                      {latestChatReply.legal_assistance.possible_relevance.length >
                        0 && (
                        <div className="p-3 rounded-lg bg-navy-950/70 border border-slate-800 space-y-1">
                          <p className="font-semibold text-white">
                            Possible Evidence Relevance (Advisory)
                          </p>
                          <ul className="list-disc pl-4 space-y-1 text-slate-300">
                            {latestChatReply.legal_assistance.possible_relevance.map(
                              (item, i) => (
                                <li key={i}>{item}</li>
                              ),
                            )}
                          </ul>
                        </div>
                      )}
                      {latestChatReply.legal_assistance.missing_information.length >
                        0 && (
                        <div className="p-3 rounded-lg bg-navy-950/70 border border-slate-800 space-y-1">
                          <p className="font-semibold text-white">
                            Missing Information / Gaps
                          </p>
                          <ul className="list-disc pl-4 space-y-1 text-slate-300">
                            {latestChatReply.legal_assistance.missing_information.map(
                              (item, i) => (
                                <li key={i}>{item}</li>
                              ),
                            )}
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
                    className="h-10 px-3 text-xs bg-navy-950 border border-slate-700 rounded-md text-slate-200 focus:border-forensic-cyan focus:outline-none"
                  >
                    <option value="auto">Auto (TA / EN / Mixed)</option>
                    <option value="en">English</option>
                    <option value="ta">Tamil (தமிழ்)</option>
                    <option value="mixed">Tamil-English</option>
                  </select>
                  <textarea
                    rows={2}
                    aria-label="Ask investigation question"
                    placeholder="Ask a question in English, Tamil, or Tanglish (Enter to send)..."
                    value={chatQuestion}
                    onChange={(e) => setChatQuestion(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void handleSendChat();
                      }
                    }}
                    className="flex-1 min-w-[260px] py-2.5 px-3.5 text-xs bg-navy-950 border border-slate-700 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none resize-none leading-relaxed"
                  />
                  <Button
                    type="submit"
                    variant="primary"
                    size="md"
                    isLoading={isSendingChat}
                    leftIcon={<Send className="h-3.5 w-3.5" aria-hidden="true" />}
                  >
                    Ask Assistant
                  </Button>
                </div>

                <label className="inline-flex items-center gap-2 text-[11px] text-slate-400 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={requireLlm}
                    onChange={(e) => setRequireLlm(e.target.checked)}
                    className="accent-forensic-blue"
                  />
                  <span>
                    Require local GGUF LLM narrative synthesis (fails with
                    explicit diagnostic if model weights/runtime are not
                    installed)
                  </span>
                </label>
              </form>
            </div>
          )}

          {/* TAB 5: INVESTIGATION GUIDANCE & SUMMARY (FR-9) */}
          {activeTab === "guidance" && guidance && (
            <div className="space-y-4">
              <AlertBanner
                tone="info"
                title="Investigation Support Disclaimer"
                message={guidance.disclaimer}
              />

              <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-1.5">
                <h3 className="text-sm font-semibold text-white">
                  Evidence-Backed Executive Summary
                </h3>
                <p className="text-xs text-slate-300 leading-relaxed">
                  {guidance.executive_summary}
                </p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                <div className="space-y-2.5">
                  <h3 className="text-sm font-semibold text-white">
                    Key Findings &amp; Supporting Sources
                  </h3>
                  {guidance.key_findings.map((f, idx) => (
                    <div
                      key={idx}
                      className="p-3.5 rounded-lg bg-navy-900/80 border border-slate-700/60 text-xs space-y-1.5"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-white">{f.title}</span>
                        <Badge
                          tone={
                            f.category === "direct_evidence"
                              ? "accent"
                              : f.category === "data_gap"
                                ? "critical"
                                : "warning"
                          }
                          mono
                        >
                          {f.category.toUpperCase()}
                        </Badge>
                      </div>
                      <p className="text-slate-300">{f.detail}</p>
                      {f.citations.length > 0 && (
                        <p className="text-[11px] font-mono text-forensic-cyan">
                          Sources: {f.citations.map((c) => c.raw_reference).join(", ")}
                        </p>
                      )}
                    </div>
                  ))}
                </div>

                <div className="space-y-4">
                  <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-2">
                    <h3 className="text-sm font-semibold text-white">
                      Recommended Investigative Next Steps
                    </h3>
                    <ul className="list-disc pl-5 text-xs text-slate-300 space-y-1.5">
                      {guidance.next_steps.map((s, i) => (
                        <li key={i}>{s}</li>
                      ))}
                    </ul>
                  </div>

                  <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-2.5">
                    <h3 className="text-sm font-semibold text-white">
                      Officer Verification Decisions ({verifications.length})
                    </h3>
                    {verifications.length === 0 ? (
                      <p className="text-xs text-slate-400">
                        No findings verified or rejected yet. Select any entity
                        or edge in the Relationship Graph or correlation card to
                        record your verification decision.
                      </p>
                    ) : (
                      <div className="space-y-2">
                        {verifications.map((v) => (
                          <div
                            key={v.id}
                            className="p-3 rounded-lg bg-navy-950/80 border border-slate-700/60 text-xs flex items-center justify-between gap-2"
                          >
                            <div>
                              <p className="font-semibold text-white">
                                {v.target_label}
                              </p>
                              <p className="text-[11px] text-slate-400">
                                {v.verified_by_name} &bull;{" "}
                                {new Date(v.verified_at).toLocaleString()}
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

                  <div className="p-4 rounded-xl bg-navy-900/80 border border-slate-700/60 space-y-2.5">
                    <h3 className="text-sm font-semibold text-white">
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
                          className="w-full text-left p-3 rounded-lg bg-navy-950/80 border border-slate-700/60 hover:border-forensic-cyan/60 text-xs text-slate-200 flex items-center justify-between gap-2 transition-colors"
                        >
                          <span>{sq.question}</span>
                          <Badge tone="accent" mono>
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
