import React from "react";
import { cn } from "../../lib/cn";

export interface StatusPillProps {
  label: string;
  value: string;
  state: "ok" | "warning" | "critical";
}

const DOT_COLOR: Record<StatusPillProps["state"], string> = {
  ok: "bg-champagne",
  warning: "bg-stone",
  critical: "bg-crimson",
};

export const StatusPill: React.FC<StatusPillProps> = ({
  label,
  value,
  state,
}) => {
  return (
    <div className="inline-flex items-center gap-2 px-3 py-1.5 bg-obsidian border border-stone/25 rounded-sm text-xs">
      <span
        aria-hidden="true"
        className={cn("h-2 w-2 rounded-full", DOT_COLOR[state])}
      />
      <span className="text-stone uppercase tracking-wider text-[10px]">
        {label}:
      </span>
      <span className="font-mono text-ivory text-[11px]">{value}</span>
    </div>
  );
};
