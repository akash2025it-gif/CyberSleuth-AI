import React from "react";
import { cn } from "../../lib/cn";

export interface PanelProps {
  title?: string;
  subtitle?: string;
  actions?: React.ReactNode;
  surface?: "graphite" | "obsidian" | "ivory";
  children: React.ReactNode;
  className?: string;
}

const SURFACE_CLASSES: Record<NonNullable<PanelProps["surface"]>, string> = {
  graphite: "bg-graphite text-ivory border-stone/20",
  obsidian: "bg-obsidian text-ivory border-stone/25",
  ivory: "bg-ivory text-obsidian border-stone/50",
};

export const Panel: React.FC<PanelProps> = ({
  title,
  subtitle,
  actions,
  surface = "graphite",
  children,
  className,
}) => {
  const isIvory = surface === "ivory";

  return (
    <section
      className={cn(
        "border rounded-sm shadow-panel",
        SURFACE_CLASSES[surface],
        className,
      )}
    >
      {(title || actions) && (
        <header
          className={cn(
            "flex items-start justify-between gap-4 px-5 py-3.5 border-b",
            isIvory ? "border-obsidian/15" : "border-stone/15",
          )}
        >
          <div>
            {title && (
              <h2
                className={cn(
                  "text-sm font-semibold tracking-wide",
                  isIvory ? "text-obsidian" : "text-ivory",
                )}
              >
                {title}
              </h2>
            )}
            {subtitle && (
              <p
                className={cn(
                  "text-xs mt-0.5",
                  isIvory ? "text-obsidian/70" : "text-stone",
                )}
              >
                {subtitle}
              </p>
            )}
          </div>
          {actions && <div className="shrink-0">{actions}</div>}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
};
