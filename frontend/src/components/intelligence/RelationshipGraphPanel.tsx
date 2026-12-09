import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  Filter,
  GitFork,
  Search,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { AlertBanner, Badge, Button, EmptyState } from "../ui";
import type {
  GraphEdgeItem,
  GraphNodeItem,
  GraphNodeType,
  RelationshipGraphResponse,
} from "../../types/intelligence";

interface RelationshipGraphPanelProps {
  graph: RelationshipGraphResponse | null;
  isLoading: boolean;
  selectedNodeTypes: GraphNodeType[];
  classificationFilter: string;
  minWeight: number;
  searchQuery: string;
  onToggleNodeType: (type: GraphNodeType) => void;
  onChangeClassification: (cls: string) => void;
  onChangeMinWeight: (w: number) => void;
  onChangeSearch: (q: string) => void;
  onApplyFilters: () => void;
}

const NODE_TYPE_OPTIONS: Array<{ value: GraphNodeType; label: string; color: string }> = [
  { value: "phone", label: "Phones", color: "#171717" },
  { value: "person", label: "Persons", color: "#B99A65" },
  { value: "imei", label: "IMEIs", color: "#4A463E" },
  { value: "imsi", label: "IMSIs", color: "#736D63" },
  { value: "ip_address", label: "IPs", color: "#3A3A3A" },
  { value: "bank_account", label: "Accounts", color: "#8D3939" },
  { value: "transaction", label: "Transactions", color: "#672323" },
];

function nodeColor(type: GraphNodeType): string {
  return NODE_TYPE_OPTIONS.find((o) => o.value === type)?.color ?? "#292929";
}

export const RelationshipGraphPanel: React.FC<RelationshipGraphPanelProps> = ({
  graph,
  isLoading,
  selectedNodeTypes,
  classificationFilter,
  minWeight,
  searchQuery,
  onToggleNodeType,
  onChangeClassification,
  onChangeMinWeight,
  onChangeSearch,
  onApplyFilters,
}) => {
  const [zoom, setZoom] = useState(1);
  const [selectedNode, setSelectedNode] = useState<GraphNodeItem | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdgeItem | null>(null);

  const nodeMap = useMemo(() => {
    const map = new Map<string, GraphNodeItem>();
    for (const n of graph?.nodes ?? []) {
      map.set(n.id, n);
    }
    return map;
  }, [graph]);

  return (
    <div className="space-y-4">
      {/* Filter & Legend Toolbar */}
      <div className="p-4 rounded-md bg-ivory/80 border border-stone/40 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-mono uppercase tracking-wider text-obsidian/65 mr-1 flex items-center gap-1">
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
                  className={`px-2.5 py-1 rounded-sm text-[11px] font-medium border transition-colors flex items-center gap-1.5 ${
                    active
                      ? "bg-white text-obsidian border-stone/60"
                      : "bg-ivory/40 text-obsidian/45 border-stone/25"
                  }`}
                >
                  <span
                    className="h-2 w-2 rounded-full inline-block"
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
              onClick={() => setZoom((z) => Math.max(0.6, Number((z - 0.15).toFixed(2))))}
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
              onClick={() => setZoom((z) => Math.min(1.8, Number((z + 0.15).toFixed(2))))}
            >
              <ZoomIn className="h-3.5 w-3.5" />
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
              placeholder="Search number, IP, IMEI, name, or account..."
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
        <div className="p-10 text-center text-xs text-obsidian/70 bg-white rounded-md border border-stone/40">
          Constructing case-scoped NetworkX entity graph...
        </div>
      ) : !graph || graph.nodes.length === 0 ? (
        <EmptyState
          surface="ivory"
          title="No Relationship Graph Entities Available"
          description={
            graph?.missing_data_notice ??
            "Process CDR, IPDR, CAF, or Bank evidence in Milestone 4 before generating relationship links."
          }
          icon={<GitFork className="h-6 w-6" />}
        />
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Interactive SVG Graph Canvas */}
          <div className="lg:col-span-8 bg-ivory border border-stone/45 rounded-md overflow-hidden flex flex-col">
            <div className="px-4 py-2.5 bg-white border-b border-stone/35 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-obsidian/75">
              <span>
                Nodes: <strong>{graph.total_nodes}</strong> • Edges:{" "}
                <strong>{graph.total_edges}</strong>
              </span>
              <span className="flex items-center gap-3">
                <span>— Direct Evidence</span>
                <span>-- Analytical Indicator</span>
              </span>
            </div>

            <div className="overflow-auto flex-1 min-h-[420px] bg-[#FAF7F0]">
              <svg
                viewBox="0 0 1000 600"
                className="w-full h-[460px] select-none"
                role="img"
                aria-label="Case Entity Relationship Graph"
              >
                <g transform={`translate(${500 * (1 - zoom)}, ${300 * (1 - zoom)}) scale(${zoom})`}>
                  {graph.edges.map((edge) => {
                    const src = nodeMap.get(edge.source);
                    const dst = nodeMap.get(edge.target);
                    if (!src || !dst) return null;
                    const isSel = selectedEdge?.id === edge.id;
                    const strokeColor =
                      edge.classification === "analytical_indicator"
                        ? "#B99A65"
                        : edge.classification === "ambiguous_identity"
                        ? "#8D3939"
                        : "#4A463E";
                    const mx = (src.x + dst.x) / 2;
                    const my = (src.y + dst.y) / 2;
                    return (
                      <g
                        key={edge.id}
                        className="cursor-pointer"
                        onClick={() => {
                          setSelectedEdge(edge);
                          setSelectedNode(null);
                        }}
                      >
                        <line
                          x1={src.x}
                          y1={src.y}
                          x2={dst.x}
                          y2={dst.y}
                          stroke={isSel ? "#672323" : strokeColor}
                          strokeWidth={isSel ? 3.5 : Math.min(3, 1.2 + edge.weight * 0.4)}
                          strokeDasharray={
                            edge.classification === "direct_evidence" ? undefined : "6 4"
                          }
                          opacity={isSel ? 1 : 0.78}
                        />
                        <line
                          x1={src.x}
                          y1={src.y}
                          x2={dst.x}
                          y2={dst.y}
                          stroke="transparent"
                          strokeWidth={12}
                        />
                        <text
                          x={mx}
                          y={my - 4}
                          textAnchor="middle"
                          fontSize="9"
                          fill="#4A463E"
                          fontFamily="monospace"
                        >
                          {edge.label}
                        </text>
                      </g>
                    );
                  })}

                  {graph.nodes.map((node) => {
                    const isSel = selectedNode?.id === node.id;
                    const fill = nodeColor(node.node_type);
                    return (
                      <g
                        key={node.id}
                        className="cursor-pointer"
                        onClick={() => {
                          setSelectedNode(node);
                          setSelectedEdge(null);
                        }}
                      >
                        {node.ambiguity_warning && (
                          <circle
                            cx={node.x}
                            cy={node.y}
                            r={23}
                            fill="none"
                            stroke="#8D3939"
                            strokeWidth={2}
                            strokeDasharray="3 3"
                          />
                        )}
                        <circle
                          cx={node.x}
                          cy={node.y}
                          r={isSel ? 20 : 16}
                          fill={fill}
                          stroke={isSel ? "#B99A65" : "#F5F1E8"}
                          strokeWidth={isSel ? 3 : 2}
                        />
                        <text
                          x={node.x}
                          y={node.y + 3}
                          textAnchor="middle"
                          fontSize="8"
                          fill="#F5F1E8"
                          fontFamily="monospace"
                          fontWeight="bold"
                        >
                          {node.node_type.slice(0, 4).toUpperCase()}
                        </text>
                        <text
                          x={node.x}
                          y={node.y + 29}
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

          {/* Right Source Evidence Inspector */}
          <div className="lg:col-span-4 bg-white border border-stone/45 rounded-md p-4 space-y-3 max-h-[510px] overflow-y-auto">
            <h3 className="text-sm font-semibold text-obsidian border-b border-stone/30 pb-2">
              Underlying Source Inspector
            </h3>

            {!selectedNode && !selectedEdge ? (
              <p className="text-xs text-obsidian/70 leading-relaxed">
                Click any entity node or connecting relationship line in the graph to inspect the underlying database records, file row/page references, and ambiguity warnings.
              </p>
            ) : selectedEdge ? (
              <div className="space-y-3 text-xs">
                <div className="space-y-1">
                  <Badge
                    tone={
                      selectedEdge.classification === "direct_evidence"
                        ? "accent"
                        : "ivory"
                    }
                    mono
                  >
                    {selectedEdge.classification.toUpperCase()}
                  </Badge>
                  <p className="font-semibold text-obsidian text-sm">
                    {selectedEdge.label}
                  </p>
                  <p className="text-obsidian/75">{selectedEdge.confidence_note}</p>
                </div>
                <div className="space-y-2">
                  <p className="text-[11px] font-mono uppercase text-obsidian/65">
                    Supporting Records ({selectedEdge.supporting_sources.length})
                  </p>
                  {selectedEdge.supporting_sources.map((src, idx) => (
                    <div
                      key={`${src.record_id}-${idx}`}
                      className="p-2.5 rounded-sm bg-ivory/75 border border-stone/35 space-y-1"
                    >
                      <div className="font-mono text-[11px] font-semibold text-crimson">
                        {src.raw_reference}
                      </div>
                      <p className="text-obsidian/85">{src.excerpt}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : selectedNode ? (
              <div className="space-y-3 text-xs">
                <div className="space-y-1">
                  <Badge tone="ivory" mono>
                    {selectedNode.node_type.toUpperCase()}
                  </Badge>
                  <p className="font-semibold text-obsidian text-sm font-mono">
                    {selectedNode.label}
                  </p>
                  {selectedNode.subtitle && (
                    <p className="text-obsidian/70">{selectedNode.subtitle}</p>
                  )}
                </div>

                {selectedNode.ambiguity_warning && (
                  <div className="p-2.5 rounded-sm bg-[#2A1515]/5 border border-crimson/40 text-crimson flex items-start gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0 mt-0.5" />
                    <span>{selectedNode.ambiguity_warning}</span>
                  </div>
                )}

                <div className="space-y-2">
                  <p className="text-[11px] font-mono uppercase text-obsidian/65">
                    Source Records ({selectedNode.source_records.length})
                  </p>
                  {selectedNode.source_records.map((src, idx) => (
                    <div
                      key={`${src.record_id}-${idx}`}
                      className="p-2.5 rounded-sm bg-ivory/75 border border-stone/35 space-y-1"
                    >
                      <div className="font-mono text-[11px] font-semibold text-crimson">
                        {src.raw_reference}
                      </div>
                      <p className="text-obsidian/85">{src.excerpt}</p>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
};
