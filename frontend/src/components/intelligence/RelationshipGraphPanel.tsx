import React, { useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Filter,
  FolderSearch,
  GitFork,
  Maximize2,
  RotateCcw,
  Search,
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
  shape: string;
}> = [
  { value: "phone", label: "Phones", color: "#171717", shape: "Circle" },
  { value: "person", label: "Subscribers", color: "#B99A65", shape: "Hexagon" },
  { value: "imei", label: "IMEIs", color: "#4A463E", shape: "Badge" },
  { value: "imsi", label: "IMSIs", color: "#736D63", shape: "Badge" },
  { value: "ip_address", label: "IPs", color: "#2D3B45", shape: "Octagon" },
  { value: "bank_account", label: "Accounts", color: "#8D3939", shape: "Diamond" },
  { value: "transaction", label: "Transactions", color: "#672323", shape: "Square" },
];

function nodeColor(type: GraphNodeType): string {
  return NODE_TYPE_OPTIONS.find((o) => o.value === type)?.color ?? "#292929";
}

function renderNodeShape(
  node: GraphNodeItem,
  fill: string,
  isSelected: boolean,
  isHighlighted: boolean,
) {
  const stroke = isSelected ? "#B99A65" : isHighlighted ? "#672323" : "#F5F1E8";
  const strokeWidth = isSelected ? 3.2 : isHighlighted ? 2.6 : 2;
  const r = isSelected ? 20 : 17;

  switch (node.node_type) {
    case "person": {
      // Hexagon for Subscriber / Person
      const pts = Array.from({ length: 6 }, (_, i) => {
        const ang = (Math.PI / 3) * i - Math.PI / 6;
        return `${(node.x + r * Math.cos(ang)).toFixed(1)},${(node.y + r * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      return <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />;
    }
    case "bank_account": {
      // Diamond for Bank / UPI Account
      const d = r + 3;
      const pts = `${node.x},${node.y - d} ${node.x + d},${node.y} ${node.x},${node.y + d} ${node.x - d},${node.y}`;
      return <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />;
    }
    case "transaction": {
      // Rounded square for Financial Transaction
      const s = r * 1.75;
      return (
        <rect
          x={node.x - s / 2}
          y={node.y - s / 2}
          width={s}
          height={s}
          rx={4}
          fill={fill}
          stroke={stroke}
          strokeWidth={strokeWidth}
        />
      );
    }
    case "imei":
    case "imsi": {
      // Pill badge for Device / SIM identifiers
      return (
        <rect
          x={node.x - 21}
          y={node.y - 13}
          width={42}
          height={26}
          rx={7}
          fill={fill}
          stroke={stroke}
          strokeWidth={strokeWidth}
        />
      );
    }
    case "ip_address": {
      // Octagon for Network IP
      const pts = Array.from({ length: 8 }, (_, i) => {
        const ang = (Math.PI / 4) * i + Math.PI / 8;
        return `${(node.x + r * Math.cos(ang)).toFixed(1)},${(node.y + r * Math.sin(ang)).toFixed(1)}`;
      }).join(" ");
      return <polygon points={pts} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />;
    }
    default:
      return <circle cx={node.x} cy={node.y} r={r} fill={fill} stroke={stroke} strokeWidth={strokeWidth} />;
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
  const panStartRef = useRef<{ clientX: number; clientY: number; panX: number; panY: number } | null>(null);

  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdgeItem | null>(null);
  const [hoveredEdgeId, setHoveredEdgeId] = useState<string | null>(null);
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

  // Group parallel/bidirectional edges so curved paths never overlap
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
          offsets.set(id, (i - (ids.length - 1) / 2) * 34);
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

  const handleFitToScreen = () => {
    if (!graph || graph.nodes.length === 0) {
      setZoom(1);
      setPan({ x: 0, y: 0 });
      return;
    }
    const xs = graph.nodes.map((n) => n.x);
    const ys = graph.nodes.map((n) => n.y);
    const minX = Math.min(...xs) - 60;
    const maxX = Math.max(...xs) + 60;
    const minY = Math.min(...ys) - 60;
    const maxY = Math.max(...ys) + 60;
    const spanX = Math.max(200, maxX - minX);
    const spanY = Math.max(150, maxY - minY);
    const fitZoom = Math.min(1.35, Math.max(0.55, Math.min(1000 / spanX, 600 / spanY)));
    const cx = (minX + maxX) / 2;
    const cy = (minY + maxY) / 2;
    setZoom(Number(fitZoom.toFixed(2)));
    setPan({ x: (500 - cx) * fitZoom, y: (300 - cy) * fitZoom });
  };

  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  const cleanSearch = searchQuery.trim().toLowerCase();

  return (
    <div className="space-y-4">
      {/* Filter & Legend Toolbar */}
      <div className="p-4 rounded-sm bg-paper border border-stone/40 shadow-panel space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="cs-eyebrow text-obsidian/65 mr-1 flex items-center gap-1">
              <Filter className="h-3.5 w-3.5" aria-hidden="true" />
              Entities:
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
                  className={`px-2.5 py-1 rounded-sm text-[11px] font-medium border transition-colors flex items-center gap-1.5 ${
                    active
                      ? "bg-white text-obsidian border-stone/60"
                      : "bg-ivory/40 text-obsidian/45 border-stone/25"
                  }`}
                >
                  <span
                    className="h-2.5 w-2.5 rounded-sm inline-block"
                    style={{ backgroundColor: opt.color }}
                  />
                  {opt.label}
                </button>
              );
            })}
          </div>

          <div className="flex items-center gap-1.5">
            <Button
              variant="ivory"
              size="sm"
              aria-label="Zoom out graph"
              onClick={() => setZoom((z) => Math.max(0.5, Number((z - 0.15).toFixed(2))))}
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </Button>
            <span className="text-[11px] font-mono text-obsidian/75 w-11 text-center">
              {Math.round(zoom * 100)}%
            </span>
            <Button
              variant="ivory"
              size="sm"
              aria-label="Zoom in graph"
              onClick={() => setZoom((z) => Math.min(2.0, Number((z + 0.15).toFixed(2))))}
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="ivory"
              size="sm"
              aria-label="Fit graph to screen"
              title="Fit to screen"
              onClick={handleFitToScreen}
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </Button>
            <Button
              variant="ivory"
              size="sm"
              aria-label="Reset graph view"
              title="Reset view"
              onClick={handleResetView}
            >
              <RotateCcw className="h-3.5 w-3.5" />
            </Button>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative flex-1 min-w-[200px]">
            <Search
              className="h-3.5 w-3.5 text-obsidian/50 absolute left-2.5 top-1/2 -translate-y-1/2"
              aria-hidden="true"
            />
            <input
              type="text"
              aria-label="Filter graph nodes"
              placeholder="Search number, IP, IMEI, subscriber, or account..."
              value={searchQuery}
              onChange={(e) => onChangeSearch(e.target.value)}
              className="w-full h-8 pl-8 pr-3 text-xs bg-white border border-stone/45 rounded-sm text-obsidian"
            />
          </div>
          <select
            aria-label="Filter relationship classification"
            value={classificationFilter}
            onChange={(e) => onChangeClassification(e.target.value)}
            className="h-8 px-2.5 text-xs bg-white border border-stone/45 rounded-sm text-obsidian"
          >
            <option value="all">All Relationship Types</option>
            <option value="direct_evidence">Direct Evidence Only</option>
            <option value="analytical_indicator">Analytical Indicators</option>
          </select>
          <select
            aria-label="Minimum edge frequency"
            value={minWeight}
            onChange={(e) => onChangeMinWeight(Number(e.target.value))}
            className="h-8 px-2.5 text-xs bg-white border border-stone/45 rounded-sm text-obsidian"
          >
            <option value={1}>Weight 1+</option>
            <option value={2}>Weight 2+</option>
            <option value={3}>Weight 3+</option>
          </select>
          <Button
            variant="danger"
            size="sm"
            className="bg-[#672323] hover:bg-[#531B1B]"
            onClick={onApplyFilters}
          >
            Apply Filters
          </Button>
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
        <div className="p-10 text-center text-xs text-obsidian/70 bg-paper rounded-sm border border-stone/40">
          Constructing case-scoped NetworkX entity graph...
        </div>
      ) : !graph || graph.nodes.length === 0 ? (
        <EmptyState
          surface="ivory"
          title="No Relationship Graph Entities Available"
          description={
            graph?.missing_data_notice ??
            "Process CDR, IPDR, CAF, or Bank evidence before generating relationship links."
          }
          icon={<GitFork className="h-6 w-6" />}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Interactive Directional SVG Graph Canvas */}
          <div className="lg:col-span-8 bg-paper border border-stone/45 rounded-sm overflow-hidden flex flex-col shadow-panel">
            <div className="px-4 py-2.5 bg-obsidian text-ivory border-b border-stone/25 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
              <span>
                Nodes: <strong className="text-champagne">{graph.total_nodes}</strong> &bull; Directed Edges:{" "}
                <strong className="text-champagne">{graph.total_edges}</strong>
              </span>
              <span className="flex flex-wrap items-center gap-3 text-stone">
                <span>&rarr; Directed Link</span>
                <span>&mdash; Direct Evidence</span>
                <span>-- Indicator / Ambiguous</span>
                <span className="hidden sm:inline text-champagne/80">Drag canvas to pan</span>
              </span>
            </div>

            <div
              className={`overflow-hidden flex-1 min-h-[440px] bg-ivory cs-forensic-dots ${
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
                className="w-full h-[460px] select-none"
                role="img"
                aria-label="Case Entity Relationship Graph"
              >
                <defs>
                  <marker
                    id="arrow-direct"
                    viewBox="0 0 10 10"
                    refX="23"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#4A463E" />
                  </marker>
                  <marker
                    id="arrow-indicator"
                    viewBox="0 0 10 10"
                    refX="23"
                    refY="5"
                    markerWidth="5.5"
                    markerHeight="5.5"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#B99A65" />
                  </marker>
                  <marker
                    id="arrow-selected"
                    viewBox="0 0 10 10"
                    refX="23"
                    refY="5"
                    markerWidth="6"
                    markerHeight="6"
                    orient="auto-start-reverse"
                  >
                    <path d="M 0 1.5 L 10 5 L 0 8.5 z" fill="#672323" />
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
                        ? "#B99A65"
                        : edge.classification === "ambiguous_identity"
                          ? "#8D3939"
                          : "#4A463E";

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
                            : "url(#arrow-direct)";

                    const showLabel = isSel || isHover || touchesSelected || graph.edges.length <= 18;

                    return (
                      <g
                        key={edge.id}
                        className="cursor-pointer"
                        onMouseEnter={() => setHoveredEdgeId(edge.id)}
                        onMouseLeave={() => setHoveredEdgeId((cur) => (cur === edge.id ? null : cur))}
                        onClick={() => {
                          setSelectedEdge(edge);
                          setSelectedNode(null);
                        }}
                      >
                        <path
                          d={pathD}
                          fill="none"
                          stroke={isSel ? "#672323" : strokeColor}
                          strokeWidth={isSel || isHover ? 3.2 : Math.min(2.8, 1.3 + edge.weight * 0.35)}
                          strokeDasharray={
                            edge.classification === "direct_evidence" ? undefined : "6 4"
                          }
                          markerEnd={markerId}
                          opacity={dimmed ? 0.2 : isSel || isHover ? 1 : 0.82}
                        />
                        <path
                          d={pathD}
                          fill="none"
                          stroke="transparent"
                          strokeWidth={14}
                        />
                        {showLabel && (
                          <g opacity={dimmed ? 0.25 : 1}>
                            <rect
                              x={cx - Math.min(68, edge.label.length * 3.1 + 6)}
                              y={cy - 10}
                              width={Math.min(136, edge.label.length * 6.2 + 12)}
                              height={14}
                              rx={2}
                              fill="#FAF8F4"
                              fillOpacity={0.9}
                              stroke={isSel ? "#672323" : "#D6CFC2"}
                              strokeWidth={0.8}
                            />
                            <text
                              x={cx}
                              y={cy}
                              textAnchor="middle"
                              fontSize="8.5"
                              fill={isSel ? "#672323" : "#292929"}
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
                    const fill = nodeColor(node.node_type);
                    const ver = verificationMap.get(`node:${node.id}`);

                    return (
                      <g
                        key={node.id}
                        className="cursor-pointer"
                        opacity={dimmed ? 0.28 : 1}
                        onClick={() => {
                          setSelectedNode(node);
                          setSelectedEdge(null);
                        }}
                      >
                        {node.ambiguity_warning && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={24}
                            fill="none"
                            stroke="#8D3939"
                            strokeWidth={1.8}
                            strokeDasharray="3 3"
                          />
                        )}
                        {isSearchMatch && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={26}
                            fill="none"
                            stroke="#B99A65"
                            strokeWidth={2.2}
                          />
                        )}
                        {renderNodeShape(node, fill, isSel, isSearchMatch)}
                        <text
                          x={node.x}
                          y={node.y + 3}
                          textAnchor="middle"
                          fontSize="7.5"
                          fill="#F5F1E8"
                          fontFamily="monospace"
                          fontWeight="bold"
                        >
                          {node.node_type.slice(0, 4).toUpperCase()}
                        </text>
                        {ver && (
                          <circle
                            cx={node.x + 15}
                            cy={node.y - 14}
                            r={5}
                            fill={ver.status === "verified" ? "#4BA86B" : "#8D3939"}
                            stroke="#FAF8F4"
                            strokeWidth={1.5}
                          />
                        )}
                        <text
                          x={node.x}
                          y={node.y + 30}
                          textAnchor="middle"
                          fontSize="10"
                          fill="#171717"
                          fontWeight="600"
                        >
                          {node.label.length > 22 ? `${node.label.slice(0, 20)}…` : node.label}
                        </text>
                      </g>
                    );
                  })}
                </g>
              </svg>
            </div>
          </div>

          {/* Right Source Evidence Inspector & Officer Verification */}
          <div className="lg:col-span-4 bg-paper border border-stone/45 rounded-sm p-4 space-y-3 max-h-[540px] overflow-y-auto shadow-panel">
            <div className="flex items-center justify-between border-b border-stone/30 pb-2">
              <div>
                <p className="cs-eyebrow text-obsidian/60">Provenance Inspector</p>
                <h3 className="text-sm font-semibold text-obsidian">
                  Evidence Traceability &amp; Verification
                </h3>
              </div>
              {onOpenEvidence && (
                <button
                  type="button"
                  onClick={onOpenEvidence}
                  className="inline-flex items-center gap-1 text-[11px] font-medium text-crimson hover:underline"
                >
                  <FolderSearch className="h-3 w-3" />
                  Open Evidence
                </button>
              )}
            </div>

            {!selectedNode && !selectedEdge ? (
              <p className="text-xs text-obsidian/70 leading-relaxed">
                Click any entity node or directed relationship arrow in the graph to inspect supporting evidence files, raw row/page references, extraction confidence, and officer verification status.
              </p>
            ) : (() => {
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
              const distinctFiles = Array.from(
                new Map(
                  sources.map((s) => [s.filename, s.sha256_prefix ?? null]),
                ).entries(),
              );

              return (
                <div className="space-y-3 text-xs">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Badge tone="ivory" mono>
                        {selectedEdge
                          ? selectedEdge.classification.toUpperCase()
                          : selectedNode!.node_type.toUpperCase()}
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
                        {ver ? `OFFICER: ${ver.status.toUpperCase()}` : "PENDING VERIFICATION"}
                      </Badge>
                    </div>
                    <p className="font-semibold text-obsidian text-sm font-mono break-all">
                      {selectedEdge ? selectedEdge.label : selectedNode!.label}
                    </p>
                    {selectedEdge ? (
                      <div className="space-y-1">
                        <p className="font-mono text-[11px] text-burgundy">
                          {nodeMap.get(selectedEdge.source)?.label ?? selectedEdge.source} &rarr;{" "}
                          {nodeMap.get(selectedEdge.target)?.label ?? selectedEdge.target}
                        </p>
                        <p className="text-obsidian/75">{selectedEdge.confidence_note}</p>
                      </div>
                    ) : selectedNode!.subtitle ? (
                      <p className="text-obsidian/70">{selectedNode!.subtitle}</p>
                    ) : null}
                  </div>

                  {selectedNode?.ambiguity_warning && (
                    <div className="p-2.5 rounded-sm bg-[#2A1515]/5 border border-crimson/40 text-crimson flex items-start gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                      <span>{selectedNode.ambiguity_warning}</span>
                    </div>
                  )}

                  {distinctFiles.length > 0 && (
                    <div className="p-2.5 rounded-sm bg-white border border-stone/30 space-y-1">
                      <p className="text-[11px] font-mono uppercase text-obsidian/65">
                        Supporting Evidence Files ({distinctFiles.length})
                      </p>
                      {distinctFiles.map(([fname, sha]) => (
                        <div key={fname} className="font-mono text-[11px] text-obsidian">
                          {fname} {sha ? `(${sha}…)` : ""}
                        </div>
                      ))}
                    </div>
                  )}

                  <div className="space-y-2">
                    <p className="text-[11px] font-mono uppercase text-obsidian/65">
                      Source Records ({sources.length})
                    </p>
                    {sources.map((src, idx) => (
                      <div
                        key={`${src.record_id}-${idx}`}
                        className="p-2.5 rounded-sm bg-white border border-stone/35 space-y-1"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-1">
                          <span className="font-mono text-[11px] font-semibold text-crimson">
                            {src.raw_reference}
                          </span>
                          <span className="font-mono text-[10px] text-obsidian/65">
                            {src.is_ocr && src.ocr_confidence != null
                              ? `OCR ${Math.round(src.ocr_confidence)}%`
                              : "Direct structured parse"}
                          </span>
                        </div>
                        <p className="text-obsidian/85">{src.excerpt}</p>
                      </div>
                    ))}
                  </div>

                  {onVerifyFinding && (
                    <div className="pt-2 border-t border-stone/30 space-y-2">
                      <p className="text-[11px] font-mono uppercase text-obsidian/65">
                        Officer Verification
                      </p>
                      {ver && (
                        <p className="text-[11px] text-obsidian/70">
                          Last reviewed by <span className="font-medium">{ver.verified_by_name}</span> on{" "}
                          {new Date(ver.verified_at).toLocaleString()}
                          {ver.notes ? ` — "${ver.notes}"` : ""}
                        </p>
                      )}
                      <input
                        type="text"
                        value={verifyNotes}
                        onChange={(e) => setVerifyNotes(e.target.value)}
                        placeholder="Optional officer verification note..."
                        className="w-full h-8 px-2.5 text-xs bg-white border border-stone/40 rounded-sm text-obsidian"
                      />
                      <div className="flex items-center gap-2">
                        <Button
                          variant="danger"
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
                        >
                          Verify Finding
                        </Button>
                        <Button
                          variant="ivory"
                          size="sm"
                          isLoading={isSavingVerification}
                          leftIcon={<XCircle className="h-3.5 w-3.5 text-crimson" />}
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
                        >
                          Reject
                        </Button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })()}
          </div>
        </div>
      )}
    </div>
  );
};
