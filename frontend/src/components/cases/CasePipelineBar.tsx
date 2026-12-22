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
  | "leads"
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
      className="mb-5 rounded-xl bg-navy-900/90 border border-slate-700/60 shadow-card px-2.5 py-2 backdrop-blur-md"
    >
      <div className="flex flex-wrap items-center gap-1.5">
        {crimeNumber && (
          <span className="px-2.5 py-1 mr-1 border-r border-slate-700/70 text-[11px] font-mono font-semibold text-forensic-cyan tracking-wide">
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
                "inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[11.5px] font-medium transition-all border whitespace-nowrap",
                active
                  ? "bg-forensic-blue text-white border-forensic-blue-bright/70 shadow-glow"
                  : "bg-transparent text-slate-400 border-transparent hover:bg-navy-800 hover:text-slate-100 hover:border-slate-700/60",
              )}
            >
              <span
                className={cn(
                  "font-mono text-[10px]",
                  active ? "text-cyan-200" : "text-slate-500",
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
