import React from "react";
import { cn } from "../../lib/cn";

export type BadgeTone =
  | "neutral"
  | "accent"
  | "ivory"
  | "warning"
  | "critical";

export interface BadgeProps {
  tone?: BadgeTone;
  mono?: boolean;
  children: React.ReactNode;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "bg-navy-900/90 text-slate-200 border-slate-700/80",
  accent: "bg-forensic-blue/20 text-forensic-cyan border-forensic-cyan/40",
  ivory: "bg-navy-700/80 text-slate-200 border-slate-600/60",
  warning: "bg-amber-500/15 text-amber-300 border-amber-500/40",
  critical: "bg-red-500/15 text-red-300 border-red-500/45",
};

export const Badge: React.FC<BadgeProps> = ({
  tone = "neutral",
  mono = false,
  children,
  className,
}) => {
  return (
    <span
      className={cn(
        "inline-flex items-center px-2 py-0.5 text-[11px] font-medium border rounded-sm tracking-wide",
        mono && "font-mono",
        TONE_CLASSES[tone],
        className,
      )}
    >
      {children}
    </span>
  );
};
