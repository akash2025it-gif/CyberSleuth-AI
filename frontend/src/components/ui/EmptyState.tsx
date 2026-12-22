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
}) => {
  return (
    <div className="border border-dashed border-slate-700/80 bg-navy-800/50 rounded-md px-6 py-10 text-center">
      {icon && (
        <div className="mx-auto mb-3 inline-flex h-10 w-10 items-center justify-center border border-forensic-cyan/30 bg-navy-700/80 text-forensic-cyan rounded-md">
          {icon}
        </div>
      )}
      <h3 className="text-sm font-semibold text-slate-100">{title}</h3>
      <p className="mt-1.5 max-w-md mx-auto text-xs leading-relaxed text-slate-400">
        {description}
      </p>
      {action && <div className="mt-4 flex justify-center">{action}</div>}
    </div>
  );
};
