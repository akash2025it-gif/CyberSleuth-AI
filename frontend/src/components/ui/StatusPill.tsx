import React from "react";
import { cn } from "../../lib/cn";

export interface StatusPillProps {
  label: string;
  value: string;
  state: "ok" | "warning" | "critical";
}

const DOT_COLOR: Record<StatusPillProps["state"], string> = {
  ok: "bg-forensic-cyan shadow-[0_0_8px_rgba(34,211,238,0.8)]",
  warning: "bg-forensic-amber shadow-[0_0_8px_rgba(245,158,11,0.7)]",
  critical: "bg-forensic-crimson shadow-[0_0_8px_rgba(239,68,68,0.7)]",
};

export const StatusPill: React.FC<StatusPillProps> = ({
  label,
  value,
  state,
}) => {
  return (
    <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-navy-900/80 border border-slate-700/60 rounded-sm text-xs">
      <span
        aria-hidden="true"
        className={cn("h-2 w-2 rounded-full", DOT_COLOR[state])}
      />
      <span className="text-slate-400 uppercase tracking-wider text-[10px]">
        {label}:
      </span>
      <span className="font-mono text-slate-100 text-[11px]">{value}</span>
    </div>
  );
};
