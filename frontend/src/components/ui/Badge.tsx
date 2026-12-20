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
  neutral: "bg-obsidian text-ivory border-obsidian/80",
  accent: "bg-champagne/20 text-champagne-ink border-champagne/60",
  ivory: "bg-ivory text-obsidian border-stone/45",
  warning: "bg-[#FBF3E4] text-[#6B4A16] border-champagne/70",
  critical: "bg-[#F8EBEB] text-[#7A2323] border-crimson/55",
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
