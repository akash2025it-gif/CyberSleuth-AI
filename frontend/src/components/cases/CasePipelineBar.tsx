import React from "react";
import {
  Bot,
  Briefcase,
  CheckCircle2,
  Clock,
  FileText,
  FolderSearch,
  GitFork,
  TrendingUp,
} from "lucide-react";
import { cn } from "../../lib/cn";

export type PipelineStageKey =
  | "case-detail"
  | "evidence"
  | "analysis"
  | "graph"
  | "timeline"
  | "chat"
  | "guidance"
  | "reports";

interface CasePipelineBarProps {
  activeStage: PipelineStageKey;
  crimeNumber?: string | null;
  onSelectStage: (stage: PipelineStageKey) => void;
}

const STAGES: Array<{
  key: PipelineStageKey;
  step: string;
  label: string;
  icon: React.ReactNode;
}> = [
  { key: "case-detail", step: "01", label: "Complaint & Case", icon: <Briefcase className="h-3.5 w-3.5" /> },
  { key: "evidence", step: "02", label: "Evidence & Hashes", icon: <FolderSearch className="h-3.5 w-3.5" /> },
  { key: "analysis", step: "03", label: "Analytics", icon: <TrendingUp className="h-3.5 w-3.5" /> },
  { key: "graph", step: "04", label: "Graph & Traceability", icon: <GitFork className="h-3.5 w-3.5" /> },
  { key: "timeline", step: "05", label: "Timeline", icon: <Clock className="h-3.5 w-3.5" /> },
  { key: "chat", step: "06", label: "AI Copilot", icon: <Bot className="h-3.5 w-3.5" /> },
  { key: "guidance", step: "07", label: "Verification", icon: <CheckCircle2 className="h-3.5 w-3.5" /> },
  { key: "reports", step: "08", label: "Reports", icon: <FileText className="h-3.5 w-3.5" /> },
];

export const CasePipelineBar: React.FC<CasePipelineBarProps> = ({
  activeStage,
  crimeNumber,
  onSelectStage,
}) => {
  return (
    <div
      role="navigation"
      aria-label="Investigation Workflow Pipeline"
      className="mb-4 rounded-md bg-paper/95 border border-stone/35 shadow-card px-2 py-2 overflow-x-auto"
    >
      <div className="flex items-center gap-1 min-w-max">
        {crimeNumber && (
          <span className="px-2.5 py-1 mr-1 border-r border-stone/30 text-[11px] font-mono font-semibold text-obsidian tracking-wide">
            {crimeNumber}
          </span>
        )}
        {STAGES.map((stage) => {
          const active = stage.key === activeStage;
          return (
            <button
              key={stage.key}
              type="button"
              onClick={() => onSelectStage(stage.key)}
              aria-current={active ? "step" : undefined}
              className={cn(
                "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-sm text-[11px] font-medium transition-colors border whitespace-nowrap",
                active
                  ? "bg-burgundy text-ivory border-burgundy shadow-sm"
                  : "bg-transparent text-obsidian/75 border-transparent hover:bg-ivory hover:text-obsidian hover:border-stone/30",
              )}
            >
              <span
                className={cn(
                  "font-mono text-[10px]",
                  active ? "text-champagne" : "text-obsidian/45",
                )}
              >
                {stage.step}
              </span>
              {stage.icon}
              <span>{stage.label}</span>
            </button>
          );
        })}
      </div>
    </div>
  );
};
