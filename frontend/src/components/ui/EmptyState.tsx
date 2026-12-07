import React from "react";

export interface EmptyStateProps {
  icon?: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
  surface?: "dark" | "ivory";
}

export const EmptyState: React.FC<EmptyStateProps> = ({
  icon,
  title,
  description,
  action,
  surface = "dark",
}) => {
  const isIvory = surface === "ivory";
  return (
    <div
      className={
        isIvory
          ? "border border-dashed border-stone/50 bg-ivory/70 rounded-sm px-6 py-10 text-center"
          : "border border-dashed border-stone/35 bg-obsidian/60 rounded-sm px-6 py-10 text-center"
      }
    >
      {icon && (
        <div
          className={
            isIvory
              ? "mx-auto mb-3 inline-flex h-10 w-10 items-center justify-center border border-stone/50 bg-white text-crimson rounded-sm"
              : "mx-auto mb-3 inline-flex h-10 w-10 items-center justify-center border border-champagne/40 bg-graphite text-champagne rounded-sm"
          }
        >
          {icon}
        </div>
      )}
      <h3
        className={
          isIvory
            ? "text-sm font-semibold text-obsidian"
            : "text-sm font-semibold text-ivory"
        }
      >
        {title}
      </h3>
      <p
        className={
          isIvory
            ? "mt-1.5 max-w-md mx-auto text-xs leading-relaxed text-obsidian/70"
            : "mt-1.5 max-w-md mx-auto text-xs leading-relaxed text-stone"
        }
      >
        {description}
      </p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
};
