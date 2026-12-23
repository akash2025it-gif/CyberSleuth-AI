import React, { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Download,
  Eye,
  FileCheck2,
  FileText,
  Mail,
  RefreshCw,
} from "lucide-react";
import {
  AlertBanner,
  Button,
  DataTable,
  EmptyState,
  Panel,
  type DataTableColumn,
} from "../ui";
import {
  downloadCaseDocumentBlobApi,
  fetchCases,
  generateCaseReportApi,
  listCaseDocumentsApi,
  previewCaseReportApi,
} from "../../lib/api";
import type { CaseListItem } from "../../types/auth";
import type {
  DocumentType,
  GeneratedDocumentItem,
  OutputFormat,
  ReportPreviewResponse,
} from "../../types/reports";

interface ReportsWorkspaceViewProps {
  token: string;
  initialCaseId?: string | null;
  onOpenCases: () => void;
}

const DOC_TYPE_OPTIONS: Array<{ value: DocumentType; label: string }> = [
  { value: "investigation_report", label: "Investigation Report" },
  { value: "case_summary", label: "Case Summary" },
  { value: "request_letter", label: "Telecom / Bank Request Letter" },
  { value: "email_draft", label: "Plain-Text Email Draft (Never Sent)" },
];

export const ReportsWorkspaceView: React.FC<ReportsWorkspaceViewProps> = ({
  token,
  initialCaseId,
  onOpenCases,
}) => {
  const [cases, setCases] = useState<CaseListItem[]>([]);
  const [selectedCaseId, setSelectedCaseId] = useState<string>(initialCaseId ?? "");
  const [documents, setDocuments] = useState<GeneratedDocumentItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  // Form state
  const [documentType, setDocumentType] = useState<DocumentType>("investigation_report");
  const [outputFormat, setOutputFormat] = useState<OutputFormat>("pdf");
  const [title, setTitle] = useState("");
  const [officerDesignation, setOfficerDesignation] = useState("");
  const [recipientName, setRecipientName] = useState("");
  const [recipientDesignation, setRecipientDesignation] = useState("");
  const [recipientOrganization, setRecipientOrganization] = useState("");
  const [recipientEmail, setRecipientEmail] = useState("");
  const [requestedRecords, setRequestedRecords] = useState("");
  const [subjectIdentifiers, setSubjectIdentifiers] = useState("");
  const [investigatorNotes, setInvestigatorNotes] = useState("");
  const [ackMissing, setAckMissing] = useState(false);

  // Preview + Confirmation state
  const [preview, setPreview] = useState<ReportPreviewResponse | null>(null);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [isGenerating, setIsGenerating] = useState(false);

  const loadCasesAndDocs = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const caseList = await fetchCases(token);
      setCases(caseList.items);
      const targetId =
        selectedCaseId && caseList.items.some((c) => c.id === selectedCaseId)
          ? selectedCaseId
          : initialCaseId && caseList.items.some((c) => c.id === initialCaseId)
            ? initialCaseId
            : (caseList.items[0]?.id ?? "");
      if (targetId && targetId !== selectedCaseId) {
        setSelectedCaseId(targetId);
      }
      if (targetId) {
        const docs = await listCaseDocumentsApi(token, targetId);
        setDocuments(docs);
      } else {
        setDocuments([]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load cases and documents.",
      );
    } finally {
      setLoading(false);
    }
  }, [initialCaseId, selectedCaseId, token]);

  useEffect(() => {
    void loadCasesAndDocs();
  }, [loadCasesAndDocs]);

  const handleDocTypeChange = (nextType: DocumentType) => {
    setDocumentType(nextType);
    setPreview(null);
    if (nextType === "email_draft") {
      setOutputFormat("txt");
    } else if (outputFormat === "txt") {
      setOutputFormat("pdf");
    }
  };

  const buildPayload = () => ({
    document_type: documentType,
    output_format: documentType === "email_draft" ? ("txt" as OutputFormat) : outputFormat,
    title: title.trim() || undefined,
    language: "en" as const,
    officer_designation: officerDesignation.trim() || undefined,
    recipient_name: recipientName.trim() || undefined,
    recipient_designation: recipientDesignation.trim() || undefined,
    recipient_organization: recipientOrganization.trim() || undefined,
    recipient_email: recipientEmail.trim() || undefined,
    requested_records: requestedRecords.trim() || undefined,
    investigator_notes: investigatorNotes.trim() || undefined,
    subject_identifiers: subjectIdentifiers
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean),
  });

  const handlePreview = async () => {
    if (!selectedCaseId) return;
    setIsPreviewing(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await previewCaseReportApi(token, selectedCaseId, buildPayload());
      setPreview(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Preview generation failed.");
    } finally {
      setIsPreviewing(false);
    }
  };

  const handleGenerateConfirmed = async () => {
    if (!selectedCaseId || !preview) return;
    setIsGenerating(true);
    setError(null);
    setStatusMessage(null);
    try {
      const created = await generateCaseReportApi(token, selectedCaseId, {
        ...buildPayload(),
        confirm_generation: true,
        acknowledge_missing_fields: ackMissing,
      });
      setPreview(null);
      setAckMissing(false);
      const docs = await listCaseDocumentsApi(token, selectedCaseId);
      setDocuments(docs);
      setStatusMessage(
        `Generated immutable v${created.version_number} (${created.output_format.toUpperCase()}): ${created.relative_output_path} · SHA-256 ${created.output_sha256_hash.slice(0, 12)}…`,
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Document generation failed.");
    } finally {
      setIsGenerating(false);
    }
  };

  const handleDownload = async (row: GeneratedDocumentItem) => {
    setError(null);
    try {
      const blob = await downloadCaseDocumentBlobApi(token, row.case_id, row.id);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = row.relative_output_path;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed.");
    }
  };

  const columns: DataTableColumn<GeneratedDocumentItem>[] = [
    {
      key: "version",
      header: "Ver",
      mono: true,
      render: (r) => `v${r.version_number}`,
    },
    {
      key: "title",
      header: "Document",
      render: (r) => (
        <div>
          <p className="font-semibold text-white">{r.title}</p>
          <p className="text-[11px] font-mono text-slate-400">{r.relative_output_path}</p>
        </div>
      ),
    },
    {
      key: "format",
      header: "Type / Format",
      mono: true,
      render: (r) => `${r.document_type} · ${r.output_format.toUpperCase()}`,
    },
    {
      key: "hash",
      header: "Output SHA-256",
      mono: true,
      render: (r) => `${r.output_sha256_hash.slice(0, 14)}…`,
    },
    {
      key: "created",
      header: "Created",
      mono: true,
      render: (r) => new Date(r.created_at).toLocaleString(),
    },
    {
      key: "download",
      header: "Action",
      render: (r) => (
        <Button
          type="button"
          variant="secondary"
          size="sm"
          leftIcon={<Download className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />}
          onClick={() => void handleDownload(r)}
        >
          Download
        </Button>
      ),
    },
  ];

  return (
    <div className="max-w-7xl mx-auto space-y-6 cs-fade-in">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="cs-eyebrow text-forensic-cyan">
            Court-Ready Dossiers &bull; SHA-256 Immutable Outputs
          </p>
          <h1 className="text-2xl sm:text-3xl font-sans font-bold text-white mt-1">
            Investigation Reports &amp; Draft Generation
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Generate immutable versioned PDF, DOCX, and plain-text email drafts grounded in case evidence citations and SHA-256 manifests.
          </p>
        </div>
        <Button
          variant="secondary"
          size="sm"
          isLoading={loading}
          leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
          onClick={() => void loadCasesAndDocs()}
        >
          Refresh
        </Button>
      </div>

      {error && <AlertBanner tone="critical" title="Report Generation Error" message={error} />}
      {statusMessage && (
        <AlertBanner tone="success" title="Immutable Document Saved" message={statusMessage} />
      )}

      {cases.length === 0 && !loading ? (
        <Panel surface="ivory" title="No Cases Available">
          <EmptyState
            title="Create an Investigation Case First"
            description="Reports and requisition drafts require an active case assigned to your account."
            action={
              <Button variant="primary" size="sm" onClick={onOpenCases}>
                Open Case Management
              </Button>
            }
          />
        </Panel>
      ) : (
        <>
          <Panel
            surface="graphite"
            title="Draft Configuration & Mandatory Field Check"
            subtitle="Outputs are saved separately from read-only evidence folders; plain-text email drafts are never auto-sent."
          >
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 text-xs text-slate-200 items-start">
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Investigation Case</label>
                <select
                  aria-label="Investigation Case"
                  value={selectedCaseId}
                  onChange={(e) => {
                    setSelectedCaseId(e.target.value);
                    setPreview(null);
                  }}
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white truncate focus:border-forensic-cyan focus:outline-none"
                >
                  {loading && cases.length === 0 ? (
                    <option value="">Loading cases...</option>
                  ) : (
                    cases.map((c) => (
                      <option key={c.id} value={c.id} className="bg-navy-900 text-white">
                        {c.crime_number} — {c.title}
                      </option>
                    ))
                  )}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Document Type</label>
                <select
                  aria-label="Document Type"
                  value={documentType}
                  onChange={(e) => handleDocTypeChange(e.target.value as DocumentType)}
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white focus:border-forensic-cyan focus:outline-none"
                >
                  {DOC_TYPE_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value} className="bg-navy-900 text-white">
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">Output Format</label>
                <select
                  aria-label="Output Format"
                  value={documentType === "email_draft" ? "txt" : outputFormat}
                  disabled={documentType === "email_draft"}
                  onChange={(e) => {
                    setOutputFormat(e.target.value as OutputFormat);
                    setPreview(null);
                  }}
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white focus:border-forensic-cyan focus:outline-none disabled:opacity-60"
                >
                  {documentType === "email_draft" ? (
                    <option value="txt">Plain Text (.txt draft only)</option>
                  ) : (
                    <>
                      <option value="pdf">PDF Document (.pdf)</option>
                      <option value="docx">Word Document (.docx)</option>
                    </>
                  )}
                </select>
              </div>

              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  Officer Rank / Designation *
                </label>
                <input
                  type="text"
                  value={officerDesignation}
                  onChange={(e) => setOfficerDesignation(e.target.value)}
                  placeholder="e.g. Inspector of Police, Cyber Crime Wing"
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  Custom Document Title (Optional)
                </label>
                <input
                  type="text"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder="Optional custom title"
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                />
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  Subject Identifiers (Comma-separated)
                </label>
                <input
                  type="text"
                  value={subjectIdentifiers}
                  onChange={(e) => setSubjectIdentifiers(e.target.value)}
                  placeholder="e.g. 9876543210, IMEI..."
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                />
              </div>

              {(documentType === "request_letter" || documentType === "email_draft") && (
                <>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                      Recipient Name / Nodal Officer *
                    </label>
                    <input
                      type="text"
                      value={recipientName}
                      onChange={(e) => setRecipientName(e.target.value)}
                      placeholder="e.g. Nodal Officer (Law Enforcement)"
                      className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                      Recipient Organization *
                    </label>
                    <input
                      type="text"
                      value={recipientOrganization}
                      onChange={(e) => setRecipientOrganization(e.target.value)}
                      placeholder="e.g. Bharti Airtel Ltd / State Bank"
                      className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                    />
                  </div>
                  {documentType === "email_draft" ? (
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                        Recipient Email (Manual Send Only) *
                      </label>
                      <input
                        type="text"
                        value={recipientEmail}
                        onChange={(e) => setRecipientEmail(e.target.value)}
                        placeholder="e.g. nodal@telecom.example.invalid"
                        className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                      />
                    </div>
                  ) : (
                    <div>
                      <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                        Recipient Designation
                      </label>
                      <input
                        type="text"
                        value={recipientDesignation}
                        onChange={(e) => setRecipientDesignation(e.target.value)}
                        placeholder="e.g. Chief Compliance Officer"
                        className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                      />
                    </div>
                  )}
                  <div className="md:col-span-3">
                    <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                      Specific Records / Identifiers Requested *
                    </label>
                    <input
                      type="text"
                      value={requestedRecords}
                      onChange={(e) => setRequestedRecords(e.target.value)}
                      placeholder="e.g. Certified CDR, CAF, and IPDR logs for MSISDN 9876543210 (01-Aug-2026 to 10-Aug-2026) under BNSS s. 94"
                      className="w-full h-9 px-3 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                    />
                  </div>
                </>
              )}

              <div className="md:col-span-3">
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  Investigator Notes (Optional)
                </label>
                <textarea
                  rows={2}
                  value={investigatorNotes}
                  onChange={(e) => setInvestigatorNotes(e.target.value)}
                  placeholder="Optional officer summary or verification instructions"
                  className="w-full p-2.5 bg-navy-950 border border-slate-700/80 rounded-md text-white placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none"
                />
              </div>
            </div>

            <div className="mt-4 flex flex-wrap items-center gap-3">
              <Button
                type="button"
                variant="primary"
                size="sm"
                isLoading={isPreviewing}
                leftIcon={<Eye className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => void handlePreview()}
              >
                Preview &amp; Validate Fields
              </Button>
            </div>
          </Panel>

          {preview && (
            <Panel
              surface="graphite"
              title={`Preview — ${preview.suggested_title} (Next Version: v${preview.next_version_number})`}
              subtitle={`Output format: ${preview.output_format.toUpperCase()} · ${preview.citations.length} citation(s) · ${preview.source_evidence_hashes.length} source hash(es)`}
            >
              <div className="space-y-4 text-xs">
                {preview.email_sending_disabled_notice && (
                  <AlertBanner
                    tone="warning"
                    title="Offline Plain-Text Email Draft"
                    message={preview.email_sending_disabled_notice}
                  />
                )}

                {preview.missing_fields.length > 0 && (
                  <div className="p-3.5 rounded-lg bg-red-950/40 border border-red-500/50 text-red-200 space-y-1.5">
                    <div className="flex items-center gap-2 font-semibold">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-red-400" />
                      <span>Missing Fields Detected Before Generation</span>
                    </div>
                    <ul className="list-disc pl-5 space-y-0.5">
                      {preview.missing_fields.map((m) => (
                        <li key={m.field_name}>
                          {m.label} ({m.required ? "Required" : "Recommended"})
                        </li>
                      ))}
                    </ul>
                    {!preview.ready_to_generate && (
                      <label className="inline-flex items-center gap-2 pt-1 font-medium cursor-pointer text-white">
                        <input
                          type="checkbox"
                          checked={ackMissing}
                          onChange={(e) => setAckMissing(e.target.checked)}
                          className="accent-forensic-blue"
                        />
                        Acknowledge missing required fields and generate draft with explicit [MISSING] markers
                      </label>
                    )}
                  </div>
                )}

                <pre className="p-4 rounded-lg bg-navy-950 border border-slate-700/70 max-h-72 overflow-y-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-slate-200">
                  {preview.preview_text}
                </pre>

                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="flex items-center gap-2 text-[11px] text-slate-400">
                    {documentType === "email_draft" ? (
                      <Mail className="h-4 w-4 text-amber-400" />
                    ) : (
                      <FileText className="h-4 w-4 text-forensic-cyan" />
                    )}
                    <span>{preview.mandatory_disclaimer}</span>
                  </div>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    isLoading={isGenerating}
                    disabled={!preview.ready_to_generate && !ackMissing}
                    leftIcon={<FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />}
                    onClick={() => void handleGenerateConfirmed()}
                    className="bg-emerald-600 hover:bg-emerald-500 border-emerald-500"
                  >
                    Confirm &amp; Generate v{preview.next_version_number} ({preview.output_format.toUpperCase()})
                  </Button>
                </div>
              </div>
            </Panel>
          )}

          <Panel
            surface="graphite"
            title="Generated Document Versions (Immutable)"
            subtitle="Every confirmed generation creates a new SHA-256 hashed version without overwriting prior files."
          >
            <DataTable
              caption="Generated case documents"
              columns={columns}
              rows={documents}
              getRowKey={(row) => row.id}
              isLoading={loading}
              emptyState={
                <EmptyState
                  title="No Generated Documents Yet"
                  description="Preview a report, request letter, or plain-text email draft above and confirm generation."
                />
              }
            />
          </Panel>
        </>
      )}
    </div>
  );
};
