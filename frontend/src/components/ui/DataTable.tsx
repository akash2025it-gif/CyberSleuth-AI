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

/**
 * Evidence-grade Warm Ivory table surface for high-legibility forensic inspection.
 */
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
        className="bg-ivory text-obsidian border border-stone/50 rounded-sm p-6 text-xs font-mono tracking-wide"
      >
        Loading records from local database...
      </div>
    );
  }

  if (rows.length === 0 && emptyState) {
    return <>{emptyState}</>;
  }

  return (
    <div className="bg-ivory text-obsidian border border-stone/60 rounded-sm overflow-x-auto">
      <table className="w-full border-collapse text-left text-xs">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="border-b border-obsidian/20 bg-obsidian/[0.04]">
            {columns.map((col) => (
              <th
                key={col.key}
                scope="col"
                className={cn(
                  "px-3.5 py-2.5 font-semibold uppercase tracking-wider text-[11px] text-obsidian/80",
                  col.align === "right" && "text-right",
                )}
              >
                {col.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-obsidian/10">
          {rows.map((row) => (
            <tr
              key={getRowKey(row)}
              className="hover:bg-champagne/15 transition-colors duration-100"
            >
              {columns.map((col) => (
                <td
                  key={col.key}
                  className={cn(
                    "px-3.5 py-2.5 align-top text-obsidian",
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
