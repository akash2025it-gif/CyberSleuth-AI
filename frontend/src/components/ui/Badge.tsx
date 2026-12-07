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
  neutral: "bg-obsidian/80 text-stone border-stone/30",
  accent: "bg-champagne/15 text-champagne border-champagne/50",
  ivory: "bg-ivory text-obsidian border-stone/50",
  warning: "bg-champagne/20 text-ivory border-champagne/60",
  critical: "bg-crimson/20 text-ivory border-crimson",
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
