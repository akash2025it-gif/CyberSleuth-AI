import React, { useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Filter,
  FolderSearch,
  GitFork,
  Globe,
  IndianRupee,
  Landmark,
  Maximize2,
  Phone,
  RotateCcw,
  Search,
  Smartphone,
  User,
  XCircle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AlertBanner, Badge, Button, EmptyState } from "../ui";
import type {
  FindingTargetKind,
  FindingVerificationItem,
  FindingVerificationStatus,
  GraphEdgeItem,
  GraphNodeItem,
  GraphNodeType,
  RelationshipGraphResponse,
  SourceCitationItem,
} from "../../types/intelligence";

interface RelationshipGraphPanelProps {
  graph: RelationshipGraphResponse | null;
  isLoading: boolean;
  selectedNodeTypes: GraphNodeType[];
  classificationFilter: string;
  minWeight: number;
  searchQuery: string;
  verifications?: FindingVerificationItem[];
  isSavingVerification?: boolean;
  onToggleNodeType: (type: GraphNodeType) => void;
  onChangeClassification: (cls: string) => void;
  onChangeMinWeight: (w: number) => void;
  onChangeSearch: (q: string) => void;
  onApplyFilters: () => void;
  onVerifyFinding?: (params: {
    targetKey: string;
    targetKind: FindingTargetKind;
    targetLabel: string;
    status: FindingVerificationStatus;
    notes?: string;
    sources: SourceCitationItem[];
  }) => void;
  onOpenEvidence?: () => void;
}

const NODE_TYPE_OPTIONS: Array<{
  value: GraphNodeType;
  label: string;
  color: string;
  glow: string;
  shape: string;
}> = [
  { value: "person", label: "Person", color: "#3B82F6", glow: "rgba(59,130,246,0.55)", shape: "Hexagon" },
  { value: "phone", label: "Phone", color: "#EF4444", glow: "rgba(239,68,68,0.55)", shape: "Circle" },
  { value: "bank_account", label: "Account", color: "#F59E0B", glow: "rgba(245,158,11,0.5)", shape: "Diamond" },
  { value: "transaction", label: "Transaction", color: "#10B981", glow: "rgba(16,185,129,0.5)", shape: "Square" },
  { value: "imei", label: "Device / IMEI", color: "#A855F7", glow: "rgba(168,85,247,0.5)", shape: "Pill" },
  { value: "imsi", label: "SIM / IMSI", color: "#8B5CF6", glow: "rgba(139,92,246,0.5)", shape: "Pill" },
  { value: "ip_address", label: "IP Address", color: "#22D3EE", glow: "rgba(34,211,238,0.55)", shape: "Octagon" },
];

function nodeStyle(type: GraphNodeType) {
  return (
    NODE_TYPE_OPTIONS.find((o) => o.value === type) ?? {
      value: type,
      label: type,
      color: "#3B82F6",
      glow: "rgba(59,130,246,0.5)",
      shape: "Circle",
    }
  );
}

function renderNodeIcon(type: GraphNodeType) {
  const cls = "h-4 w-4";
  switch (type) {
    case "person":
      return <User className={cls} aria-hidden="true" />;
    case "phone":
      return <Phone className={cls} aria-hidden="true" />;
    case "bank_account":
      return <Landmark className={cls} aria-hidden="true" />;
    case "transaction":
      return <IndianRupee className={cls} aria-hidden="true" />;
    case "imei":
      return <Smartphone className={cls} aria-hidden="true" />;
    case "imsi":
      return <Cpu className={cls} aria-hidden="true" />;
    case "ip_address":
      return <Globe className={cls} aria-hidden="true" />;
    default:
      return <GitFork className={cls} aria-hidden="true" />;
  }
}

function renderNodeShape(
  node: GraphNodeItem,
  fill: string,
  glow: string,
  isSelected: boolean,
  isHighlighted: boolean,
) {
  const stroke = isSelected ? "#FFFFFF" : isHighlighted ? "#F59E0B" : "#E2E8F0";
  const strokeWidth = isSelected ? 3 : isHighlighted ? 2.5 : 1.5;
  const r = isSelected ? 22 : 19;

  const halo = (
    <circle
      cx={node.x}
      cy={node.y}
      r={r + (isSelected ? 11 : 7)}
      fill={glow}
      opacity={isSelected ? 0.55 : isHighlighted ? 0.45 : 0.25}
    />
  );

  switch (node.node_type) {
    case "person": {
      const pts = Array.from({ length: 6 }, (_, i) => {
        const ang = (Math.PI / 3) * i - Math.PI / 6;
        return `${(node.x + r * Math.cos(ang)).toFixed(1)},${(node.y + r * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      return (
        <>
          {halo}
          <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />
        </>
      );
    }
    case "bank_account": {
      const d = r + 3;
      const pts = `${node.x},${node.y - d} ${node.x + d},${node.y} ${node.x},${node.y + d} ${node.x - d},${node.y}`;
      return (
        <>
          {halo}
          <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />
        </>
      );
    }
    case "transaction": {
      const s = r * 1.78;
      return (
        <>
          {halo}
          <rect
            x={node.x - s / 2}
            y={node.y - s / 2}
            width={s}
            height={s}
            rx={6}
            fill={fill}
            stroke={stroke}
            strokeWidth={strokeWidth}
          />
        </>
      );
    }
    case "imei":
    case "imsi": {
      return (
        <>
          {halo}
          <rect
            x={node.x - 24}
            y={node.y - 14}
            width={48}
            height={28}
            rx={8}
            fill={fill}
            stroke={stroke}
            strokeWidth={strokeWidth}
          />
        </>
      );
    }
    case "ip_address": {
      const pts = Array.from({ length: 8 }, (_, i) => {
        const ang = (Math.PI / 4) * i + Math.PI / 8;
        return `${(node.x + r * Math.cos(ang)).toFixed(1)},${(node.y + r * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      return (
        <>
          {halo}
          <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />
        </>
      );
    }
    default:
      return (
        <>
          {halo}
          <circle cx={node.x} cy={node.y} r={r} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />
        </>
      );
  }
}

export const RelationshipGraphPanel: React.FC<RelationshipGraphPanelProps> = ({
  graph,
  isLoading,
  selectedNodeTypes,
  classificationFilter,
  minWeight,
  searchQuery,
  verifications = [],
  isSavingVerification = false,
  onToggleNodeType,
  onChangeClassification,
  onChangeMinWeight,
  onChangeSearch,
  onApplyFilters,
  onVerifyFinding,
  onOpenEvidence,
}) => {
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [isPanning, setIsPanning] = useState(false);
  const panStartRef = useRef<{
    clientX: number;
    clientY: number;
    panX: number;
    panY: number;
  } | null>(null);

  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdgeItem | null>(null);
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);
  const [inspectorTab, setInspectorTab] = useState<"details" | "evidence">("details");
  const [verifyNotes, setVerifyNotes] = useState("");

  const verificationMap = useMemo(() => {
    const m = new Map<string, FindingVerificationItem>();
    for (const v of verifications) {
      m.set(v.target_key, v);
    }
    return m;
  }, [verifications]);

  const nodeMap = useMemo(() => {
    const map = new Map<string, GraphNodeItem>();
    for (const n of graph?.nodes ?? []) {
      map.set(n.id, n);
    }
    return map;
  }, [graph]);

  const edgeCurveOffsets = useMemo(() => {
    const pairCounts = new Map<string, string[]>();
    for (const edge of graph?.edges ?? []) {
      const pairKey = [edge.source, edge.target].sort().join("::");
      const list = pairCounts.get(pairKey) ?? [];
      list.push(edge.id);
      pairCounts.set(pairKey, list);
    }
    const offsets = new Map<string, number>();
    for (const ids of pairCounts.values()) {
      if (ids.length === 1) {
        offsets.set(ids[0], 0);
      } else {
        ids.forEach((id, i) => {
          offsets.set(id, (i - (ids.length - 1) / 2) * 36);
        });
      }
    }
    return offsets;
  }, [graph]);

  const neighborIds = useMemo(() => {
    const set = new Set<string>();
    if (!selectedNode) return set;
    set.add(selectedNode.id);
    for (const e of graph?.edges ?? []) {
      if (e.source === selectedNode.id) set.add(e.target);
      if (e.target === selectedNode.id) set.add(e.source);
    }
    return set;
  }, [graph, selectedNode]);

  const linkedEntityStats = useMemo(() => {
    if (!selectedNode || !graph) return { total: 0, accounts: 0, transactions: 0, devices: 0 };
    const connectedIds = new Set<string>();
    for (const e of graph.edges) {
      if (e.source === selectedNode.id) connectedIds.add(e.target);
      if (e.target === selectedNode.id) connectedIds.add(e.source);
    }
    let accounts = 0;
    let transactions = 0;
    let devices = 0;
    connectedIds.forEach((id) => {
      const n = nodeMap.get(id);
      if (!n) return;
      if (n.node_type === "bank_account") accounts++;
      else if (n.node_type === "transaction") transactions++;
      else if (n.node_type === "imei" || n.node_type === "imsi") devices++;
    });
    return { total: connectedIds.size, accounts, transactions, devices };
  }, [selectedNode, graph, nodeMap]);

  const handleFitToScreen = () => {
    if (!graph || graph.nodes.length === 0) {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }
    const xs = graph.nodes.map((n) => n.x);
    const ys = graph.nodes.map((n) => n.y);
    const minX = Math.min(...xs) - 70;
    const maxX = Math.max(...xs) + 70;
    const minY = Math.min(...ys) - 70;
    const maxY = Math.max(...ys) + 70;
    const spanX = Math.max(220, maxX - minX);
    const spanY = Math.max(160, maxY - minY);
    const fitZoom = Math.min(1.35, Math.max(0.55, Math.min(1000 / spanX, 600 / spanY)));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    setZoom(Number(fitZoom.toFixed(2)));
    setPan({ x: (500 - cx) * fitZoom, y: (300 - cy) * fitZoom });
  };

  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
    setSelectedNode(null);
    setSelectedEdge(null);
  };

  const cleanSearch = searchQuery.trim().toLowerCase();

  return (
    <div className="space-y-4">
      {/* Top Graph Control Bar */}
      <div className="rounded-xl cs-glass-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-forensic-blue/20 border border-forensic-cyan/35 flex items-center justify-center text-forensic-cyan">
              <GitFork className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <h2 className="text-sm font-semibold text-white">
                Relationship Graph{graph?.crime_number ? ` — ${graph.crime_number}` : ""}
              </h2>
              <p className="text-[11px] font-mono text-slate-400">
                {graph
                  ? `${graph.total_nodes} entities • ${graph.total_edges} verified links`
                  : "Case-scoped entity correlation"}
              </p>
            </div>
          </div>

          {/* Search & Dropdown Filters */}
          <div className="flex flex-wrap items-center gap-2 flex-1 justify-end min-w-[260px]">
            <div className="relative flex-1 min-w-[180px] max-w-xs">
              <Search
                className="h-3.5 w-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2"
                aria-hidden="true"
              />
              <input
                type="text"
                aria-label="Filter graph nodes"
                placeholder="Search entities..."
                value={searchQuery}
                onChange={(e) => onChangeSearch(e.target.value)}
                className="w-full h-8 pl-8 pr-3 text-xs bg-navy-950/90 border border-slate-700/80 rounded-md text-slate-100 placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
              />
            </div>
            <select
              aria-label="Filter relationship classification"
              value={classificationFilter}
              onChange={(e) => onChangeClassification(e.target.value)}
              className="h-8 px-2.5 text-xs bg-navy-950/90 border border-slate-700/80 rounded-md text-slate-200 focus:border-forensic-cyan focus:outline-none"
            >
              <option value="all">All Relationships</option>
              <option value="direct_evidence">Direct Evidence Only</option>
              <option value="analytical_indicator">Analytical Indicators</option>
            </select>
            <select
              aria-label="Minimum edge frequency"
              value={minWeight}
              onChange={(e) => onChangeMinWeight(Number(e.target.value))}
              className="h-8 px-2.5 text-xs bg-navy-950/90 border border-slate-700/80 rounded-md text-slate-200 focus:border-forensic-cyan focus:outline-none"
            >
              <option value={1}>Weight 1+</option>
              <option value={2}>Weight 2+</option>
              <option value={3}>Weight 3+</option>
            </select>
            <Button variant="primary" size="sm" onClick={onApplyFilters}>
              Apply Filters
            </Button>
          </div>
        </div>

        {/* Entity Type Toggle Legend & Zoom Controls */}
        <div className="flex flex-wrap items-center justify-between gap-3 pt-2.5 border-t border-slate-800/80">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="cs-eyebrow text-slate-400 mr-1 flex items-center gap-1">
              <Filter className="h-3 w-3 text-forensic-cyan" aria-hidden="true" />
              Legend:
            </span>
            {NODE_TYPE_OPTIONS.map((opt) => {
              const active =
                selectedNodeTypes.length === 0 ||
                selectedNodeTypes.includes(opt.value);
              return (
                <button
                  key={opt.value}
                  type="button"
                  onClick={() => onToggleNodeType(opt.value)}
                  title={`${opt.label} (${opt.shape})`}
                  className={`px-2.5 py-1 rounded-full text-[11px] font-medium border transition-all flex items-center gap-1.5 ${
                    active
                      ? "bg-navy-900/90 text-slate-100 border-slate-600/80 hover:border-forensic-cyan/60"
                      : "bg-navy-950/40 text-slate-500 border-slate-800 opacity-60"
                  }`}
                >
                  <span
                    className="h-2.5 w-2.5 rounded-full inline-block shrink-0"
                    style={{
                      backgroundColor: opt.color,
                      boxShadow: active ? `0 0 8px ${opt.glow}` : "none",
                    }}
                  />
                  {opt.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant="secondary"
              size="sm"
              aria-label="Zoom out graph"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.15).toFixed(2))))}
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </Button>
            <span className="text-[11px] font-mono text-forensic-cyan w-11 text-center">
              {Math.round(zoom * 100)}%
            </span>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Zoom in graph"
              onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.15).toFixed(2))))}
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Fit graph to screen"
              title="Fit to screen"
              onClick={handleFitToScreen}
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="secondary"
              size="sm"
              aria-label="Reset graph view"
              title="Reset view"
              onClick={handleResetView}
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>
      </div>

      {graph && graph.ambiguity_notices.length > 0 && (
        <AlertBanner
          tone="warning"
          title="Identity & Attribution Ambiguity Warnings"
          message={graph.ambiguity_notices.slice(0, 3).join(" | ")}
        />
      )}

      {isLoading ? (
        <div className="p-12 text-center text-xs font-mono text-forensic-cyan rounded-xl cs-glass-card">
          Constructing case-scoped NetworkX entity graph...
        </div>
      ) : !graph || graph.nodes.length === 0 ? (
        <EmptyState
          title="No Relationship Graph Entities Available"
          description={
            graph?.missing_data_notice ??
            "Process CDR, IPDR, CAF, or Bank evidence before generating relationship links."
          }
          icon={<GitFork className="h-6 w-6" />}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Interactive Dark Cyber-Forensics SVG Graph Canvas */}
          <div className="lg:col-span-8 rounded-xl border border-slate-700/70 bg-navy-950 overflow-hidden flex flex-col shadow-elevated">
            <div className="px-4 py-2.5 bg-navy-900/90 border-b border-slate-800/90 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
              <span className="text-slate-300">
                Nodes: <strong className="text-forensic-cyan">{graph.total_nodes}</strong>{" "}
                &bull; Directed Edges:{" "}
                <strong className="text-forensic-cyan">{graph.total_edges}</strong>
              </span>
              <span className="flex flex-wrap items-center gap-3 text-slate-400">
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-4 h-0.5 bg-forensic-cyan inline-block" /> Direct Evidence
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-4 h-0 border-t-2 border-dashed border-amber-400 inline-block" />{" "}
                  Indicator
                </span>
                <span className="inline-flex items-center gap-1.5">
                  <span className="w-4 h-0 border-t-2 border-dashed border-red-400 inline-block" />{" "}
                  Ambiguous
                </span>
                <span className="hidden sm:inline text-slate-500">Drag canvas to pan</span>
              </span>
            </div>

            <div
              className={`relative overflow-hidden flex-1 min-h-[480px] cs-forensic-dots bg-[radial-gradient(ellipse_at_center,_rgba(37,99,235,0.16)_0%,_rgba(5,10,20,1)_72%)] ${
                isPanning ? "cursor-grabbing" : "cursor-grab"
              }`}
              onMouseDown={(e) => {
                if ((e.target as HTMLElement).closest("g.cursor-pointer")) return;
                setIsPanning(true);
                panStartRef.current = {
                  clientX: e.clientX,
                  clientY: e.clientY,
                  panX: pan.x,
                  panY: pan.y,
                };
              }}
              onMouseMove={(e) => {
                if (!isPanning || !panStartRef.current) return;
                const dx = e.clientX - panStartRef.current.clientX;
                const dy = e.clientY - panStartRef.current.clientY;
                setPan({
                  x: panStartRef.current.panX + dx,
                  y: panStartRef.current.panY + dy,
                });
              }}
              onMouseUp={() => {
                setIsPanning(false);
                panStartRef.current = null;
              }}
              onMouseLeave={() => {
                setIsPanning(false);
                panStartRef.current = null;
              }}
            >
              <svg
                viewBox="0 0 1000 600"
                className="w-full h-[500px] select-none"
                role="img"
                aria-label="Case Entity Relationship Graph"
              >
                <defs>
                  <marker
                    id="arrow-direct"
                    viewBox="0 0 10 10"
                    refX="25"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#22D3EE" />
                  </marker>
                  <marker
                    id="arrow-indicator"
                    viewBox="0 0 10 10"
                    refX="25"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#F59E0B" />
                  </marker>
                  <marker
                    id="arrow-ambiguous"
                    viewBox="0 0 10 10"
                    refX="25"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#EF4444" />
                  </marker>
                  <marker
                    id="arrow-selected"
                    viewBox="0 0 10 10"
                    refX="25"
                    refY="5"
                    markerWidth="6.5"
                    markerHeight="6.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#FFFFFF" />
                  </marker>
                </defs>

                <g
                  transform={`translate(${500 * (1 - zoom) + pan.x}, ${300 * (1 - zoom) + pan.y}) scale(${zoom})`}
                >
                  {graph.edges.map((edge) => {
                    const src = nodeMap.get(edge.source);
                    const dst = nodeMap.get(edge.target);
                    if (!src || !dst) return null;

                    const isSel = selectedEdge?.id === edge.id;
                    const isHover = hoveredEdgeId === edge.id;
                    const touchesSelected =
                      selectedNode &&
                      (edge.source === selectedNode.id || edge.target === selectedNode.id);
                    const dimmed = Boolean(selectedNode && !touchesSelected && !isSel);

                    const strokeColor =
                      edge.classification === "analytical_indicator"
                        ? "#F59E0B"
                        : edge.classification === "ambiguous_identity"
                          ? "#EF4444"
                          : "#22D3EE";

                    const curveOffset = edgeCurveOffsets.get(edge.id) ?? 0;
                    const dx = dst.x - src.x;
                    const dy = dst.y - src.y;
                    const len = Math.max(1, Math.hypot(dx, dy));
                    const nxVec = -dy / len;
                    const nyVec = dx / len;
                    const cx = (src.x + dst.x) / 2 + nxVec * curveOffset;
                    const cy = (src.y + dst.y) / 2 + nyVec * curveOffset;
                    const pathD =
                      curveOffset === 0
                        ? `M ${src.x} ${src.y} L ${dst.x} ${dst.y}`
                        : `M ${src.x} ${src.y} Q ${cx} ${cy} ${dst.x} ${dst.y}`;

                    const markerId =
                      edge.directed === false
                        ? undefined
                        : isSel
                          ? "url(#arrow-selected)"
                          : edge.classification === "analytical_indicator"
                            ? "url(#arrow-indicator)"
                            : edge.classification === "ambiguous_identity"
                              ? "url(#arrow-ambiguous)"
                              : "url(#arrow-direct)";

                    const showLabel =
                      isSel || isHover || touchesSelected || graph.edges.length <= 8;

                    return (
                      <g
                        key={edge.id}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredEdgeId(edge.id)}
                        onMouseLeave={() =>
                          setHoveredEdgeId((cur) => (cur === edge.id ? null : cur))
                        }
                        onClick={() => {
                          setSelectedEdge(edge);
                          setSelectedNode(null);
                          setInspectorTab("evidence");
                        }}
                      >
                        <path
                          d={pathD}
                          fill="none"
                          stroke={isSel ? "#FFFFFF" : strokeColor}
                          strokeWidth={
                            isSel || isHover
                              ? 3.2
                              : Math.min(2.8, 1.3 + edge.weight * 0.35)
                          }
                          strokeDasharray={
                            edge.classification === "direct_evidence" ? undefined : "6 4"
                          }
                          markerEnd={markerId}
                          opacity={dimmed ? 0.16 : isSel || isHover ? 1 : 0.72}
                        />
                        <path d={pathD} fill="none" stroke="transparent" strokeWidth={16} />
                        {showLabel && (
                          <g opacity={dimmed ? 0.2 : 1}>
                            <rect
                              x={cx - Math.min(72, edge.label.length * 3.2 + 8)}
                              y={cy - 10}
                              width={Math.min(144, edge.label.length * 6.4 + 16)}
                              height={15}
                              rx={4}
                              fill="#0B1528"
                              fillOpacity={0.92}
                              stroke={isSel ? "#FFFFFF" : strokeColor}
                              strokeOpacity={0.55}
                              strokeWidth={0.9}
                            />
                            <text
                              x={cx}
                              y={cy + 0.5}
                              textAnchor="middle"
                              fontSize="8.5"
                              fill={isSel ? "#FFFFFF" : "#E2E8F0"}
                              fontFamily="monospace"
                              fontWeight={isSel ? "700" : "500"}
                            >
                              {edge.label}
                            </text>
                          </g>
                        )}
                      </g>
                    );
                  })}

                  {graph.nodes.map((node) => {
                    const isSel = selectedNode?.id === node.id;
                    const isSearchMatch = Boolean(
                      cleanSearch && node.label.toLowerCase().includes(cleanSearch),
                    );
                    const dimmed = Boolean(
                      (selectedNode && !neighborIds.has(node.id)) ||
                        (cleanSearch && !isSearchMatch),
                    );
                    const style = nodeStyle(node.node_type);
                    const ver = verificationMap.get(`node:${node.id}`);

                    return (
                      <g
                        key={node.id}
                        className="cursor-pointer"
                        opacity={dimmed ? 0.24 : 1}
                        onClick={() => {
                          setSelectedNode(node);
                          setSelectedEdge(null);
                          setInspectorTab("details");
                        }}
                      >
                        {node.ambiguity_warning && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={29}
                            fill="none"
                            stroke="#F59E0B"
                            strokeWidth={1.6}
                            strokeDasharray="4 3"
                          />
                        )}
                        {isSearchMatch && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={31}
                            fill="none"
                            stroke="#22D3EE"
                            strokeWidth={2.2}
                          />
                        )}
                        {renderNodeShape(node, style.color, style.glow, isSel, isSearchMatch)}
                        <text
                          x={node.x}
                          y={node.y + 3}
                          textAnchor="middle"
                          fontSize="7.5"
                          fill="#FFFFFF"
                          fontFamily="monospace"
                          fontWeight="bold"
                        >
                          {node.node_type.slice(0, 4).toUpperCase()}
                        </text>
                        {ver && (
                          <circle
                            cx={node.x + 17}
                            cy={node.y - 16}
                            r={5.5}
                            fill={ver.status === "verified" ? "#10B981" : "#EF4444"}
                            stroke="#050A14"
                            strokeWidth={1.5}
                          />
                        )}
                        <text
                          x={node.x}
                          y={node.y + 34}
                          textAnchor="middle"
                          fontSize="10.5"
                          fill="#F1F5F9"
                          fontWeight="600"
                        >
                          {node.label.length > 22 ? `${node.label.slice(0, 20)}…` : node.label}
                        </text>
                        {node.subtitle && (
                          <text
                            x={node.x}
                            y={node.y + 46}
                            textAnchor="middle"
                            fontSize="8.5"
                            fill="#94A3B8"
                            fontFamily="monospace"
                          >
                            {node.subtitle.length > 24
                              ? `${node.subtitle.slice(0, 22)}…`
                              : node.subtitle}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </g>
              </svg>
            </div>
          </div>

          {/* Right Tabbed Entity Details & Evidence Provenance Panel */}
          <div className="lg:col-span-4 rounded-xl cs-glass-card flex flex-col max-h-[552px] overflow-hidden">
            {/* Inspector Tabs */}
            <div className="grid grid-cols-2 border-b border-slate-700/60 bg-navy-900/70">
              <button
                type="button"
                onClick={() => setInspectorTab("details")}
                className={`py-3 text-xs font-semibold transition-colors border-b-2 ${
                  inspectorTab === "details"
                    ? "text-white border-forensic-cyan bg-forensic-blue/10"
                    : "text-slate-400 border-transparent hover:text-slate-200"
                }`}
              >
                Entity Details
              </button>
              <button
                type="button"
                onClick={() => setInspectorTab("evidence")}
                className={`py-3 text-xs font-semibold transition-colors border-b-2 ${
                  inspectorTab === "evidence"
                    ? "text-white border-forensic-cyan bg-forensic-blue/10"
                    : "text-slate-400 border-transparent hover:text-slate-200"
                }`}
              >
                Evidence
              </button>
            </div>

            <div className="p-5 overflow-y-auto flex-1 space-y-4">
              {!selectedNode && !selectedEdge ? (
                <div className="py-8 text-center space-y-3">
                  <div className="mx-auto h-11 w-11 rounded-xl bg-forensic-blue/15 border border-forensic-cyan/30 flex items-center justify-center text-forensic-cyan">
                    <GitFork className="h-5 w-5" aria-hidden="true" />
                  </div>
                  <h3 className="text-sm font-semibold text-white">
                    Select a Node or Edge
                  </h3>
                  <p className="text-xs text-slate-400 leading-relaxed">
                    Click any entity node or directed relationship line on the
                    canvas to inspect linked entities, SHA-256 evidence
                    provenance, and officer verification controls.
                  </p>
                </div>
              ) : (
                (() => {
                  const targetKey = selectedEdge
                    ? `edge:${selectedEdge.id}`
                    : `node:${selectedNode!.id}`;
                  const targetKind: FindingTargetKind = selectedEdge ? "edge" : "node";
                  const targetLabel = selectedEdge
                    ? `${selectedEdge.label} (${selectedEdge.source} → ${selectedEdge.target})`
                    : `${selectedNode!.node_type.toUpperCase()}: ${selectedNode!.label}`;
                  const sources = selectedEdge
                    ? selectedEdge.supporting_sources
                    : selectedNode!.source_records;
                  const ver = verificationMap.get(targetKey);
                  const style = selectedNode ? nodeStyle(selectedNode.node_type) : null;
                  const distinctFiles = Array.from(
                    new Map(
                      sources.map((s) => [s.filename, s.sha256_prefix ?? null]),
                    ).entries(),
                  );

                  return (
                    <div className="space-y-4 text-xs">
                      {/* Entity / Edge Header Card */}
                      <div className="flex items-start gap-3">
                        <div
                          className="h-10 w-10 rounded-full flex items-center justify-center text-white shrink-0 border border-white/20"
                          style={{
                            backgroundColor: style?.color ?? "#2563EB",
                            boxShadow: style ? `0 0 16px ${style.glow}` : undefined,
                          }}
                        >
                          {selectedNode ? (
                            renderNodeIcon(selectedNode.node_type)
                          ) : (
                            <ArrowRight className="h-4 w-4" aria-hidden="true" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1 space-y-1">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone="accent" mono>
                              {selectedEdge
                                ? selectedEdge.classification.toUpperCase()
                                : style?.label.toUpperCase()}
                            </Badge>
                            <Badge
                              tone={
                                ver?.status === "verified"
                                  ? "accent"
                                  : ver?.status === "rejected"
                                    ? "critical"
                                    : "warning"
                              }
                              mono
                            >
                              {ver
                                ? `OFFICER: ${ver.status.toUpperCase()}`
                                : "PENDING VERIFICATION"}
                            </Badge>
                          </div>
                          <p className="font-semibold text-white text-sm font-mono break-all">
                            {selectedEdge ? selectedEdge.label : selectedNode!.label}
                          </p>
                          {selectedEdge ? (
                            <p className="font-mono text-[11px] text-forensic-cyan">
                              {nodeMap.get(selectedEdge.source)?.label ?? selectedEdge.source}{" "}
                              &rarr;{" "}
                              {nodeMap.get(selectedEdge.target)?.label ?? selectedEdge.target}
                            </p>
                          ) : (
                            selectedNode!.subtitle && (
                              <p className="text-slate-400">{selectedNode!.subtitle}</p>
                            )
                          )}
                        </div>
                      </div>

                      {selectedNode?.ambiguity_warning && (
                        <div className="p-3 rounded-lg bg-amber-950/40 border border-amber-500/45 text-amber-200 flex items-start gap-2">
                          <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-amber-400" />
                          <span>{selectedNode.ambiguity_warning}</span>
                        </div>
                      )}

                      {inspectorTab === "details" && selectedNode && (
                        <div className="space-y-3">
                          <div className="p-3.5 rounded-lg bg-navy-900/80 border border-slate-700/60 space-y-2">
                            <p className="cs-eyebrow text-slate-400">Linked Entities</p>
                            <ul className="space-y-1.5 text-slate-200 font-mono text-[11.5px]">
                              <li>&bull; {linkedEntityStats.total} Total Connected Nodes</li>
                              <li>&bull; {linkedEntityStats.accounts} Bank / UPI Accounts</li>
                              <li>&bull; {linkedEntityStats.transactions} Transactions</li>
                              <li>&bull; {linkedEntityStats.devices} Devices / SIMs</li>
                            </ul>
                          </div>

                          {distinctFiles.length > 0 && (
                            <div className="p-3.5 rounded-lg bg-navy-900/80 border border-slate-700/60 space-y-1.5">
                              <p className="cs-eyebrow text-slate-400">
                                Supporting Evidence Files ({distinctFiles.length})
                              </p>
                              {distinctFiles.map(([fname, sha]) => (
                                <div key={fname} className="font-mono text-[11px] text-forensic-cyan break-all">
                                  {fname} {sha ? `(${sha}…)` : ""}
                                </div>
                              ))}
                            </div>
                          )}
                        </div>
                      )}

                      {/* Evidence Source Records (Always visible in tests/evidence flow) */}
                      <div className="space-y-2">
                        <p className="cs-eyebrow text-slate-400">
                          Source Records ({sources.length})
                        </p>
                        {sources.map((src, idx) => (
                          <div
                            key={`${src.record_id}-${idx}`}
                            className="p-3 rounded-lg bg-navy-900/85 border border-slate-700/60 space-y-1"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-1">
                              <span className="font-mono text-[11px] font-semibold text-forensic-cyan break-all">
                                {src.raw_reference}
                              </span>
                              <span className="font-mono text-[10px] text-slate-400">
                                {src.is_ocr && src.ocr_confidence != null
                                  ? `OCR ${Math.round(src.ocr_confidence)}%`
                                  : "Direct structured parse"}
                              </span>
                            </div>
                            <p className="text-slate-300 leading-relaxed">{src.excerpt}</p>
                          </div>
                        ))}
                      </div>

                      {onOpenEvidence && (
                        <Button
                          variant="primary"
                          size="sm"
                          onClick={onOpenEvidence}
                          leftIcon={<FolderSearch className="h-3.5 w-3.5" />}
                          rightIcon={<ArrowRight className="h-3.5 w-3.5" />}
                          className="w-full"
                        >
                          View Evidence
                        </Button>
                      )}

                      {onVerifyFinding && (
                        <div className="pt-3 border-t border-slate-700/60 space-y-2.5">
                          <p className="cs-eyebrow text-slate-400">Officer Verification</p>
                          {ver && (
                            <p className="text-[11px] text-slate-400">
                              Last reviewed by{" "}
                              <span className="font-semibold text-slate-200">
                                {ver.verified_by_name}
                              </span>{" "}
                              on {new Date(ver.verified_at).toLocaleString()}
                              {ver.notes ? ` — "${ver.notes}"` : ""}
                            </p>
                          )}
                          <input
                            type="text"
                            value={verifyNotes}
                            onChange={(e) => setVerifyNotes(e.target.value)}
                            placeholder="Optional officer verification note..."
                            className="w-full h-8 px-3 text-xs bg-navy-950/90 border border-slate-700/80 rounded-md text-slate-100 placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                          />
                          <div className="flex items-center gap-2">
                            <Button
                              variant="primary"
                              size="sm"
                              isLoading={isSavingVerification}
                              leftIcon={<CheckCircle2 className="h-3.5 w-3.5" />}
                              onClick={() => {
                                onVerifyFinding({
                                  targetKey,
                                  targetKind,
                                  targetLabel,
                                  status: "verified",
                                  notes: verifyNotes,
                                  sources,
                                });
                                setVerifyNotes("");
                              }}
                              className="flex-1 bg-emerald-600 hover:bg-emerald-500 border-emerald-500"
                            >
                              Verify Finding
                            </Button>
                            <Button
                              variant="danger"
                              size="sm"
                              isLoading={isSavingVerification}
                              leftIcon={<XCircle className="h-3.5 w-3.5" />}
                              onClick={() => {
                                onVerifyFinding({
                                  targetKey,
                                  targetKind,
                                  targetLabel,
                                  status: "rejected",
                                  notes: verifyNotes,
                                  sources,
                                });
                                setVerifyNotes("");
                              }}
                              className="flex-1"
                            >
                              Reject
                            </Button>
                          </div>
                        </div>
                      )}
                    </div>
                  );
                })()
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
