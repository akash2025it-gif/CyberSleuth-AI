import React from "react";
import { cn } from "../../lib/cn";

export interface DataTableColumn<T> {
  key: string;
  header: string;
  mono?: boolean;
  align?: "left" | "right";
  render: (row: T) => React.ReactNode;
}

export interface DataTableProps<T> {
  caption: string;
  columns: DataTableColumn<T>[];
  rows: T[];
  getRowKey: (row: T) => string;
  isLoading?: boolean;
  emptyState?: React.ReactNode;
}

export function DataTable<T>({
  caption,
  columns,
  rows,
  getRowKey,
  isLoading = false,
  emptyState,
}: DataTableProps<T>) {
  if (isLoading) {
    return (
      <div
        role="status"
        aria-live="polite"
        className="bg-navy-800/90 text-slate-300 border border-slate-700/60 rounded-md p-6 text-xs font-mono tracking-wide"
      >
        Loading records from local database...
      </div>
    );
  }

  if (rows.length === 0 && emptyState) {
    return <>{emptyState}</>;
  }

  return (
    <div className="bg-navy-800/90 text-slate-100 border border-slate-700/60 rounded-md overflow-x-auto shadow-panel">
      <table className="w-full border-collapse text-left text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-slate-700/70 bg-navy-900/70">
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={cn(
                  "px-4 py-3 font-semibold uppercase tracking-wider text-[11px] text-slate-400",
                  col.align === "right" && "text-right",
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-800/90">
          {rows.map((row) => (
            <tr
              key={getRowKey(row)}
              className="hover:bg-forensic-blue/10 transition-colors duration-100"
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn(
                    "px-4 py-3 align-top text-slate-200",
                    col.mono && "font-mono text-[11.5px]",
                    col.align === "right" && "text-right",
                  )}
                >
                  {col.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
