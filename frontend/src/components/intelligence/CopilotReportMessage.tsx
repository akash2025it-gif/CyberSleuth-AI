import React, { useMemo, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Eye,
  FileText,
  Landmark,
  Network,
  PhoneCall,
  ShieldCheck,
  UserCheck,
} from "lucide-react";
import { Badge } from "../ui";
import type { SourceCitationItem } from "../../types/intelligence";
import {
  parseCopilotReportSections,
  parseStructuredEvidenceRecord,
  type StructuredEvidenceCard,
} from "../../lib/forensicEvidenceFormatter";

interface CopilotReportMessageProps {
  content: string;
  sourceRefs?: Array<Record<string, unknown>>;
  onInspectCitation: (citation: SourceCitationItem) => void;
}

function cardIcon(recordType: string): React.ReactNode {
  switch (recordType) {
    case "cdr":
      return <PhoneCall className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />;
    case "ipdr":
      return <Network className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />;
    case "caf":
      return <UserCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />;
    case "bank":
      return <Landmark className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />;
    default:
      return <FileText className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />;
  }
}

export const CopilotReportMessage: React.FC<CopilotReportMessageProps> = ({
  content,
  sourceRefs = [],
  onInspectCitation,
}) => {
  const [showRawText, setShowRawText] = useState(false);

  const sections = useMemo(() => parseCopilotReportSections(content), [content]);

  const cards = useMemo<StructuredEvidenceCard[]>(() => {
    const counts: Record<string, number> = {};
    return sourceRefs.slice(0, 8).map((raw) => {
      const cit = raw as unknown as SourceCitationItem;
      const key = (cit.record_type || "record").toLowerCase();
      counts[key] = (counts[key] ?? 0) + 1;
      return parseStructuredEvidenceRecord(cit, counts[key]);
    });
  }, [sourceRefs]);

  if (!sections.hasStructuredSections && cards.length === 0) {
    return (
      <pre className="whitespace-pre-wrap break-words font-sans leading-relaxed text-[12.5px] overflow-x-hidden">
        {content}
      </pre>
    );
  }

  return (
    <div className="space-y-4 text-xs text-slate-100">
      {/* 1. Investigation Summary */}
      {sections.summaryLines.length > 0 && (
        <section className="space-y-1.5">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-forensic-cyan">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            <span>1. Investigation Summary</span>
          </div>
          <div className="p-3 rounded-lg bg-navy-900/75 border border-slate-700/70 space-y-1.5 leading-relaxed text-[12.5px] text-slate-100">
            {sections.summaryLines.map((line, i) => (
              <p key={i} className="break-words">
                {line}
              </p>
            ))}
          </div>
        </section>
      )}

      {/* 2. Key Evidence Findings */}
      {sections.findingLines.length > 0 && (
        <section className="space-y-1.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-amber-300">
              2. Key Evidence Findings
            </span>
            <Badge tone="warning" mono>
              ANALYTICAL INDICATORS — REQUIRES OFFICER REVIEW
            </Badge>
          </div>
          <div className="p-3 rounded-lg bg-navy-900/75 border border-amber-500/30 space-y-1.5 leading-relaxed text-[12px] text-slate-200">
            {sections.findingLines.map((line, i) => (
              <p key={i} className="break-words">
                {line}
              </p>
            ))}
          </div>
        </section>
      )}

      {/* 3. Individual Evidence Records */}
      {cards.length > 0 && (
        <section className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-300">
              3. Individual Evidence Records ({cards.length})
            </span>
            <Badge tone="accent" mono>
              VERIFIED SOURCE RECORDS
            </Badge>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {cards.map((card, idx) => (
              <article
                key={`${card.citation.raw_reference ?? idx}-${idx}`}
                className="p-3 rounded-lg bg-navy-950/85 border border-slate-700/75 space-y-2 flex flex-col justify-between"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-slate-800">
                    <span className="inline-flex items-center gap-1.5 font-mono text-[11px] font-bold text-white">
                      {cardIcon(card.recordType)}
                      <span>{card.heading}</span>
                    </span>
                    <span className="text-[10px] font-mono text-slate-400">
                      Record #{card.recordNumber}
                    </span>
                  </div>

                  <dl className="space-y-1 text-[11.5px]">
                    {card.fields.map((f) => (
                      <div key={f.label} className="flex flex-wrap justify-between gap-x-2 gap-y-0.5">
                        <dt className="text-slate-400">{f.label}:</dt>
                        <dd
                          className={`font-medium text-right break-all ${
                            f.value === "Not available in source data"
                              ? "text-slate-500 italic"
                              : "text-slate-100"
                          }`}
                        >
                          {f.value}
                        </dd>
                      </div>
                    ))}
                  </dl>
                </div>

                <div className="pt-2 border-t border-slate-800/80 flex flex-wrap items-center justify-between gap-2">
                  <div className="min-w-0 text-[10.5px] text-slate-400">
                    <span className="block truncate" title={card.filename}>
                      <strong className="text-slate-300">File:</strong> {card.filename}
                    </span>
                  </div>
                  <button
                    type="button"
                    onClick={() => onInspectCitation(card.citation)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-navy-900 border border-forensic-cyan/40 text-forensic-cyan hover:bg-forensic-blue/20 hover:text-white text-[11px] font-medium transition-colors shrink-0"
                  >
                    <Eye className="h-3 w-3" aria-hidden="true" />
                    <span>View Original Evidence</span>
                  </button>
                </div>
              </article>
            ))}
          </div>
        </section>
      )}

      {/* 4. Missing Information / Limitations */}
      {sections.limitationLines.length > 0 && (
        <section className="space-y-1.5">
          <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-300">
            <AlertTriangle className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />
            <span>4. Missing Information / Limitations</span>
          </div>
          <div className="p-3 rounded-lg bg-navy-900/60 border border-slate-700/60 space-y-1.5 text-[11.5px] text-slate-300 leading-relaxed">
            <p className="font-semibold text-amber-200">Additional Information Required</p>
            {sections.limitationLines.map((line, i) => (
              <p key={i} className="break-words">
                &bull; {line}
              </p>
            ))}
          </div>
        </section>
      )}

      {/* 5. Evidence Sources */}
      {cards.length > 0 && (
        <section className="space-y-1.5 pt-1 border-t border-slate-700/60">
          <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block">
            5. Evidence Sources
          </span>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
            {cards.map((card, idx) => (
              <div
                key={`src-${idx}`}
                className="px-2.5 py-2 rounded bg-navy-950/75 border border-slate-800 flex items-center justify-between gap-2 text-[11px]"
              >
                <div className="min-w-0">
                  <p className="text-slate-200 font-medium truncate" title={card.sourceLabel}>
                    {card.sourceLabel}
                  </p>
                  <p className="text-[10.5px] text-slate-400 truncate" title={`${card.filename} · Record ${card.recordNumber}`}>
                    {card.filename} &bull; Record {card.recordNumber}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onInspectCitation(card.citation)}
                  className="text-[10.5px] font-medium text-forensic-cyan hover:underline shrink-0"
                >
                  View Original Evidence
                </button>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Optional Expandable Technical Text */}
      <div>
        <button
          type="button"
          onClick={() => setShowRawText((v) => !v)}
          className="inline-flex items-center gap-1 text-[10.5px] font-mono text-slate-400 hover:text-slate-200"
        >
          {showRawText ? (
            <>
              <ChevronUp className="h-3 w-3" aria-hidden="true" />
              <span>Hide Technical Details</span>
            </>
          ) : (
            <>
              <ChevronDown className="h-3 w-3" aria-hidden="true" />
              <span>Show Technical Details</span>
            </>
          )}
        </button>
        {showRawText && (
          <pre className="mt-2 p-2.5 rounded bg-navy-950 border border-slate-800 whitespace-pre-wrap break-words font-mono text-[11px] text-slate-300 overflow-x-hidden">
            {content}
          </pre>
        )}
      </div>
    </div>
  );
};
