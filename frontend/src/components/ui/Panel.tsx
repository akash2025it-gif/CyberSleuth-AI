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
  graphite: "bg-navy-800/90 text-slate-100 border-slate-700/60",
  obsidian: "bg-navy-900/95 text-slate-100 border-slate-700/50",
  ivory: "bg-navy-800/95 text-slate-100 border-slate-700/60",
};

export const Panel: React.FC<PanelProps> = ({
  title,
  subtitle,
  actions,
  surface = "graphite",
  children,
  className,
}) => {
  return (
    <section
      className={cn(
        "border rounded-md shadow-panel backdrop-blur-sm",
        SURFACE_CLASSES[surface],
        className,
      )}
    >
      {(title || actions) && (
        <header className="flex items-start justify-between gap-4 px-5 py-3.5 border-b border-slate-700/50">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-wide text-slate-100">
                {title}
              </h2>
            )}
            {subtitle && (
              <p className="text-xs mt-0.5 text-slate-400">{subtitle}</p>
            )}
          </div>
          {actions && <div className="shrink-0">{actions}</div>}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
};
