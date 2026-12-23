import React, { useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import {
  AlertTriangle,
  CheckCircle2,
  Database,
  Eye,
  FileSearch,
  FolderSearch,
  Play,
  RefreshCw,
  RotateCcw,
  ScanText,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { AlertBanner, Badge, Button, EmptyState } from "../ui";
import {
  fetchFileImportReportApi,
  fetchParsedRecordsApi,
  getProcessingJobStatusApi,
  listEvidenceFilesApi,
  listProcessingJobsApi,
  processEvidenceApi,
  resumeProcessingJobApi,
  retryProcessingJobApi,
  reviewOcrExtractApi,
  scanEvidenceFolderApi,
  triggerOptionalOcrApi,
  updateEvidenceSelectionApi,
  uploadEvidenceFilesApi,
  verifyEvidenceIntegrityApi,
} from "../../lib/api";
import { isBrowserWebMode, isDesktopElectronMode } from "../../lib/runtime";
import type {
  EvidenceCategory,
  EvidenceFileItem,
  FileImportReportResponse,
  IntegrityVerificationResponse,
  OcrReviewDecision,
  ParsedRecordType,
  ParsedRecordsPageResponse,
  ProcessingJobResponse,
} from "../../types/evidence";

interface CaseEvidenceWorkspaceProps {
  token: string;
  caseId: string;
  evidenceFolderPath: string | null;
  onAssignFolder: () => void;
  onDataChanged?: () => void;
}

const EDITABLE_CATEGORIES: Array<{ value: EvidenceCategory; label: string }> = [
  { value: "cdr", label: "CDR" },
  { value: "ipdr", label: "IPDR" },
  { value: "caf", label: "CAF" },
  { value: "bank", label: "Bank Statement" },
  { value: "document", label: "Document / PDF" },
  { value: "image", label: "Image" },
  { value: "other", label: "Other Text" },
];

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function statusBadgeTone(
  status: string,
): "accent" | "ivory" | "neutral" | "critical" {
  switch (status) {
    case "parsed":
    case "verified":
    case "completed":
      return "accent";
    case "parsed_with_warnings":
    case "completed_with_warnings":
    case "confirmed":
      return "ivory";
    case "failed":
    case "mismatch":
    case "missing":
      return "critical";
    default:
      return "neutral";
  }
}

export const CaseEvidenceWorkspace: React.FC<CaseEvidenceWorkspaceProps> = ({
  token,
  caseId,
  evidenceFolderPath,
  onAssignFolder,
  onDataChanged,
}) => {
  const [files, setFiles] = useState<EvidenceFileItem[]>([]);
  const [jobs, setJobs] = useState<ProcessingJobResponse[]>([]);
  const [scanWarnings, setScanWarnings] = useState<string[]>([]);
  const [integrityResult, setIntegrityResult] =
    useState<IntegrityVerificationResponse | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [isLoading, setIsLoading] = useState(true);
  const [isScanning, setIsScanning] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number>(0);
  const [isDragging, setIsDragging] = useState(false);
  const [uploadWarnings, setUploadWarnings] = useState<string[]>([]);
  const [isVerifying, setIsVerifying] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [isRunningOcr, setIsRunningOcr] = useState(false);

  // Explicit investigator confirmation modals
  const [showConfirmParseModal, setShowConfirmParseModal] = useState(false);
  const [showConfirmOcrModal, setShowConfirmOcrModal] = useState(false);
  const [ocrLanguage, setOcrLanguage] = useState("eng");

  // Import & rejection report drawer/modal
  const [activeReport, setActiveReport] =
    useState<FileImportReportResponse | null>(null);

  // Parsed records inspection tab
  const [recordTab, setRecordTab] = useState<ParsedRecordType>("cdr");
  const [evidenceFilter, setEvidenceFilter] = useState<"all" | "documents" | "images" | "transactions">("all");
  const [recordsPage, setRecordsPage] =
    useState<ParsedRecordsPageResponse | null>(null);
  const [recordsLoading, setRecordsLoading] = useState(false);
  const [lowConfidenceOnly, setLowConfidenceOnly] = useState(false);

  // Investigator low-confidence OCR review modal
  const [reviewingOcrItem, setReviewingOcrItem] = useState<Record<
    string,
    unknown
  > | null>(null);
  const [ocrReviewDecision, setOcrReviewDecision] =
    useState<OcrReviewDecision>("approved");
  const [ocrCorrectedText, setOcrCorrectedText] = useState("");
  const [ocrReviewNotes, setOcrReviewNotes] = useState("");
  const [isSubmittingOcrReview, setIsSubmittingOcrReview] = useState(false);

  const loadWorkspace = useCallback(async () => {
    setIsLoading(true);
    setError(null);
    try {
      const [fileRows, jobRows] = await Promise.all([
        listEvidenceFilesApi(token, caseId),
        listProcessingJobsApi(token, caseId),
      ]);
      setFiles(fileRows);
      setJobs(jobRows);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load evidence inventory.",
      );
    } finally {
      setIsLoading(false);
    }
  }, [caseId, token]);

  const loadParsedRecords = useCallback(
    async (type: ParsedRecordType, onlyLowConf = lowConfidenceOnly) => {
      setRecordsLoading(true);
      try {
        const res = await fetchParsedRecordsApi(
          token,
          caseId,
          type,
          1,
          20,
          type === "documents" ? onlyLowConf : false,
        );
        setRecordsPage(res);
      } catch {
        setRecordsPage(null);
      } finally {
        setRecordsLoading(false);
      }
    },
    [caseId, lowConfidenceOnly, token],
  );

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  useEffect(() => {
    void loadParsedRecords(recordTab);
  }, [loadParsedRecords, recordTab]);

  const selectedSupportedFiles = useMemo(
    () =>
      files.filter(
        (f) => f.is_selected && f.processing_status !== "unsupported",
      ),
    [files],
  );

  const ocrEligibleFiles = useMemo(
    () =>
      files.filter(
        (f) =>
          f.is_selected &&
          (f.ocr_recommended ||
            f.file_extension === ".pdf" ||
            f.detected_category === "image"),
      ),
    [files],
  );

  const filteredFiles = useMemo(() => {
    if (evidenceFilter === "all") return files;
    if (evidenceFilter === "documents") {
      return files.filter((f) => {
        const cat = f.confirmed_category ?? f.detected_category;
        return cat === "document" || cat === "caf" || f.file_extension === ".pdf";
      });
    }
    if (evidenceFilter === "images") {
      return files.filter((f) => {
        const cat = f.confirmed_category ?? f.detected_category;
        return cat === "image" || [".png", ".jpg", ".jpeg", ".webp"].includes(f.file_extension.toLowerCase());
      });
    }
    return files.filter((f) => {
      const cat = f.confirmed_category ?? f.detected_category;
      return cat === "bank" || cat === "cdr" || cat === "ipdr" || [".csv", ".xlsx", ".xls"].includes(f.file_extension.toLowerCase());
    });
  }, [evidenceFilter, files]);

  const handleScanFolder = async () => {
    setIsScanning(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await scanEvidenceFolderApi(token, caseId);
      setFiles(res.files);
      setScanWarnings(res.warnings);
      setStatusMessage(
        `Scanned ${res.scanned_count} file(s): ${res.supported_count} supported, ${res.unsupported_count} unsupported. Original files untouched; ready for investigator review.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Folder scan failed.");
    } finally {
      setIsScanning(false);
    }
  };

  const handleVerifyIntegrity = async () => {
    setIsVerifying(true);
    setError(null);
    setStatusMessage(null);
    try {
      const res = await verifyEvidenceIntegrityApi(token, caseId);
      setIntegrityResult(res);
      await loadWorkspace();
      setStatusMessage(
        `SHA-256 verification finished: ${res.verified_count} verified, ${res.mismatch_count} mismatch, ${res.missing_count} missing.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Integrity verification failed.",
      );
    } finally {
      setIsVerifying(false);
    }
  };

  const handleUpdateFile = async (
    fileId: string,
    payload: { confirmed_category?: EvidenceCategory; is_selected?: boolean },
  ) => {
    setError(null);
    try {
      const updated = await updateEvidenceSelectionApi(
        token,
        caseId,
        fileId,
        payload,
      );
      setFiles((prev) => prev.map((f) => (f.id === fileId ? updated : f)));
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update file selection.",
      );
    }
  };

  const pollJobUntilSettled = useCallback(
    async (initialJob: ProcessingJobResponse): Promise<ProcessingJobResponse> => {
      let current = initialJob;
      let attempts = 0;
      while (
        (current.status === "queued" || current.status === "running") &&
        attempts < 120
      ) {
        await new Promise((resolve) => window.setTimeout(resolve, 400));
        current = await getProcessingJobStatusApi(token, caseId, current.id);
        setJobs((prev) => {
          const rest = prev.filter((j) => j.id !== current.id);
          return [current, ...rest];
        });
        attempts += 1;
      }
      return current;
    },
    [caseId, token],
  );

  const handleBrowserUploadFiles = async (selectedList: FileList | File[]) => {
    const fileArr = Array.from(selectedList);
    if (fileArr.length === 0) return;
    setIsUploading(true);
    setUploadProgress(0);
    setError(null);
    setStatusMessage(null);
    setUploadWarnings([]);
    try {
      const res = await uploadEvidenceFilesApi(token, caseId, fileArr, (pct) => {
        setUploadProgress(pct);
      });
      const warningsList: string[] = [];
      for (const dup of res.skipped_duplicates) {
        warningsList.push(`Duplicate skipped: ${dup.filename} (${dup.reason})`);
      }
      for (const rej of res.rejected_files) {
        warningsList.push(`Rejected: ${rej.filename} (${rej.reason})`);
      }
      setUploadWarnings(warningsList);
      await loadWorkspace();
      if (res.uploaded_files.length > 0) {
        setStatusMessage(
          `Uploaded ${res.uploaded_files.length} file(s) to private case storage with SHA-256 verification. Review categories and confirm parsing below.`,
        );
      } else if (warningsList.length > 0) {
        setError(warningsList[0]);
      }
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Evidence upload failed.");
    } finally {
      setIsUploading(false);
      setIsDragging(false);
    }
  };

  const handleConfirmProcess = async () => {
    setIsProcessing(true);
    setError(null);
    setStatusMessage(null);
    try {
      const initialJob = await processEvidenceApi(token, caseId, {
        confirm_processing: true,
        file_ids: selectedSupportedFiles.map((f) => f.id),
        async_mode: isBrowserWebMode(),
      });
      setShowConfirmParseModal(false);
      setJobs((prev) => [initialJob, ...prev.filter((j) => j.id !== initialJob.id)]);
      const job =
        initialJob.status === "queued" || initialJob.status === "running"
          ? await pollJobUntilSettled(initialJob)
          : initialJob;
      await loadWorkspace();
      await loadParsedRecords(recordTab);
      setStatusMessage(
        `Batch job ${job.status}: ${job.completed_files}/${job.total_files} file(s) completed, ${job.total_parsed_rows} row(s) parsed, ${job.total_rejected_rows} row(s) rejected.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Batch processing failed.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleRetryJob = async (jobId: string) => {
    setIsProcessing(true);
    setError(null);
    try {
      const retried = await retryProcessingJobApi(token, caseId, jobId);
      setJobs((prev) => [retried, ...prev.filter((j) => j.id !== retried.id)]);
      const settled = await pollJobUntilSettled(retried);
      await loadWorkspace();
      await loadParsedRecords(recordTab);
      setStatusMessage(
        `Retried job ${settled.status}: ${settled.completed_files}/${settled.total_files} file(s), ${settled.total_parsed_rows} total parsed.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to retry job.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleResumeJob = async (jobId: string) => {
    setIsProcessing(true);
    setError(null);
    try {
      const job = await resumeProcessingJobApi(token, caseId, jobId);
      await loadWorkspace();
      await loadParsedRecords(recordTab);
      setStatusMessage(
        `Resumed job ${job.status}: ${job.completed_files}/${job.total_files} file(s), ${job.total_parsed_rows} total parsed.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to resume job.");
    } finally {
      setIsProcessing(false);
    }
  };

  const handleConfirmOcr = async () => {
    setIsRunningOcr(true);
    setError(null);
    try {
      const res = await triggerOptionalOcrApi(token, caseId, {
        confirm_ocr: true,
        file_ids: ocrEligibleFiles.map((f) => f.id),
        language: ocrLanguage,
      });
      setShowConfirmOcrModal(false);
      await loadWorkspace();
      if (recordTab === "documents") {
        await loadParsedRecords("documents");
      }
      setStatusMessage(res.message);
      onDataChanged?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "OCR execution failed.");
    } finally {
      setIsRunningOcr(false);
    }
  };

  const handleOpenOcrReview = (item: Record<string, unknown>) => {
    setReviewingOcrItem(item);
    const currentStatus = String(item.review_status ?? "pending_review");
    setOcrReviewDecision(
      currentStatus === "corrected" || currentStatus === "rejected_unusable"
        ? (currentStatus as OcrReviewDecision)
        : "approved",
    );
    setOcrCorrectedText(
      String(item.reviewed_text ?? item.extracted_text ?? ""),
    );
    setOcrReviewNotes(String(item.review_notes ?? ""));
  };

  const handleSubmitOcrReview = async () => {
    if (!reviewingOcrItem) return;
    setIsSubmittingOcrReview(true);
    setError(null);
    try {
      await reviewOcrExtractApi(
        token,
        caseId,
        String(reviewingOcrItem.id),
        {
          decision: ocrReviewDecision,
          reviewed_text:
            ocrReviewDecision === "corrected" ? ocrCorrectedText : undefined,
          review_notes: ocrReviewNotes || undefined,
        },
      );
      setReviewingOcrItem(null);
      await loadParsedRecords("documents", lowConfidenceOnly);
      setStatusMessage(
        `OCR review saved (${ocrReviewDecision}) for ${String(reviewingOcrItem.raw_reference ?? "extract")}.`,
      );
      onDataChanged?.();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to save OCR review.",
      );
    } finally {
      setIsSubmittingOcrReview(false);
    }
  };

  const handleOpenImportReport = async (fileId: string) => {
    setError(null);
    try {
      const report = await fetchFileImportReportApi(token, caseId, fileId);
      setActiveReport(report);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load report.");
    }
  };

  const latestJob = jobs[0] ?? null;

  if (!evidenceFolderPath && isDesktopElectronMode() && files.length === 0) {
    return (
      <EmptyState
        title="No Evidence Folder Assigned"
        description="CyberSleuth AI never auto-selects folders or parses files automatically. Manually assign a single read-only local evidence folder to begin intake."
        icon={<FolderSearch className="h-6 w-6" />}
        action={
          <Button variant="primary" size="sm" onClick={onAssignFolder}>
            Assign Evidence Folder
          </Button>
        }
      />
    );
  }

  return (
    <div className="space-y-5">
      {/* Browser Private Evidence Upload Panel */}
      {isBrowserWebMode() && (
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            if (e.dataTransfer.files?.length) {
              void handleBrowserUploadFiles(e.dataTransfer.files);
            }
          }}
          className={`p-5 rounded-xl border-2 border-dashed transition-all ${
            isDragging
              ? "border-forensic-cyan bg-forensic-blue/15"
              : "border-slate-700/80 bg-navy-900/75"
          }`}
        >
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <div className="h-10 w-10 rounded-lg bg-forensic-blue/20 border border-forensic-cyan/35 flex items-center justify-center text-forensic-cyan shrink-0">
                <Upload className="h-5 w-5" aria-hidden="true" />
              </div>
              <div>
                <h3 className="text-sm font-semibold text-white">
                  Upload Evidence Files to Private Case Storage
                </h3>
                <p className="text-xs text-slate-400 mt-0.5">
                  Drag and drop CDR, IPDR, CAF, bank statements, PDFs, or scanned images. SHA-256
                  is computed on upload; parsing only starts after your explicit confirmation.
                </p>
              </div>
            </div>
            <label className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-forensic-blue hover:bg-forensic-blue-bright text-white text-xs font-semibold cursor-pointer shadow-glow transition-colors">
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              <span>{isUploading ? `Uploading (${uploadProgress}%)…` : "Select Evidence Files"}</span>
              <input
                type="file"
                multiple
                disabled={isUploading}
                className="sr-only"
                aria-label="Upload evidence files"
                onChange={(e) => {
                  if (e.target.files?.length) {
                    void handleBrowserUploadFiles(e.target.files);
                    e.target.value = "";
                  }
                }}
              />
            </label>
          </div>
          {isUploading && (
            <div className="mt-3 w-full bg-navy-950 rounded-full h-2 overflow-hidden border border-slate-800">
              <div
                className="bg-gradient-to-r from-forensic-blue to-forensic-cyan h-2 transition-all"
                style={{ width: `${uploadProgress}%` }}
              />
            </div>
          )}
        </div>
      )}

      {/* Action Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 rounded-xl bg-navy-900/80 border border-slate-700/60">
        <div className="space-y-0.5 min-w-0">
          <p className="text-[10.5px] font-mono uppercase tracking-wider text-forensic-cyan">
            {evidenceFolderPath ? "Read-Only Evidence Source Folder" : "Private Case Evidence Workspace"}
          </p>
          <p className="text-xs font-mono text-slate-200 truncate">
            {evidenceFolderPath ?? "Server-managed private storage (SHA-256 verified)"}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {evidenceFolderPath && (
            <Button
              variant="secondary"
              size="sm"
              isLoading={isScanning}
              leftIcon={<FolderSearch className="h-3.5 w-3.5 text-forensic-cyan" aria-hidden="true" />}
              onClick={() => void handleScanFolder()}
            >
              Scan Folder
            </Button>
          )}
          <Button
            variant="secondary"
            size="sm"
            disabled={files.length === 0}
            isLoading={isVerifying}
            leftIcon={<ShieldCheck className="h-3.5 w-3.5 text-emerald-400" aria-hidden="true" />}
            onClick={() => void handleVerifyIntegrity()}
          >
            Verify SHA-256
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={ocrEligibleFiles.length === 0}
            leftIcon={<ScanText className="h-3.5 w-3.5 text-amber-400" aria-hidden="true" />}
            onClick={() => setShowConfirmOcrModal(true)}
          >
            Optional OCR ({ocrEligibleFiles.length})
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={selectedSupportedFiles.length === 0}
            leftIcon={<Play className="h-3.5 w-3.5" aria-hidden="true" />}
            onClick={() => setShowConfirmParseModal(true)}
          >
            Process Selected ({selectedSupportedFiles.length})
          </Button>
        </div>
      </div>

      {error && <AlertBanner tone="critical" title="Evidence Operation Error" message={error} />}

      {statusMessage && (
        <AlertBanner tone="success" title="Evidence Status" message={statusMessage} />
      )}

      {uploadWarnings.length > 0 && (
        <AlertBanner
          tone="warning"
          title={`Upload Validation Notices (${uploadWarnings.length})`}
          message={uploadWarnings.slice(0, 4).join(" | ")}
        />
      )}

      {scanWarnings.length > 0 && (
        <AlertBanner
          tone="warning"
          title={`Scan Warnings (${scanWarnings.length})`}
          message={scanWarnings.slice(0, 4).join(" | ")}
        />
      )}

      {integrityResult && integrityResult.mismatch_count > 0 && (
        <AlertBanner
          tone="critical"
          title="SHA-256 Integrity Alert"
          message={`${integrityResult.mismatch_count} file(s) differ from baseline SHA-256 hashes and are blocked from parsing.`}
        />
      )}

      {latestJob && (
        <div className="p-3.5 rounded-xl bg-navy-900/85 border border-slate-700/60 flex flex-wrap items-center justify-between gap-3 text-xs">
          <div className="flex flex-wrap items-center gap-3">
            <Badge tone={statusBadgeTone(latestJob.status)} mono>
              JOB: {latestJob.status.toUpperCase()}
            </Badge>
            <span className="text-slate-200">
              Files: <strong className="text-white">{latestJob.completed_files}</strong>/{latestJob.total_files}
              {latestJob.failed_files > 0 && (
                <span className="text-red-400 font-semibold">
                  {" "}
                  ({latestJob.failed_files} failed)
                </span>
              )}
            </span>
            <span className="text-slate-300 font-mono">
              Read: {latestJob.total_rows_read} • Parsed: {latestJob.total_parsed_rows} • Rejected:{" "}
              {latestJob.total_rejected_rows}
              {typeof latestJob.progress_percent === "number" && (
                <> • Progress: {latestJob.progress_percent}%</>
              )}
            </span>
            {latestJob.current_file_name && (
              <span className="text-forensic-cyan font-mono">
                Active: {latestJob.current_file_name}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            {latestJob.status === "failed" && (
              <Button
                variant="danger"
                size="sm"
                isLoading={isProcessing}
                leftIcon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => void handleRetryJob(latestJob.id)}
              >
                Retry Job
              </Button>
            )}
            {(latestJob.status === "interrupted" ||
              (latestJob.status !== "failed" &&
                latestJob.status !== "queued" &&
                latestJob.status !== "running" &&
                latestJob.completed_files < latestJob.total_files)) && (
              <Button
                variant="secondary"
                size="sm"
                isLoading={isProcessing}
                leftIcon={<RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={() => void handleResumeJob(latestJob.id)}
              >
                Resume Job
              </Button>
            )}
          </div>
        </div>
      )}

      {/* Evidence File Repository Table */}
      <div className="rounded-xl border border-slate-700/60 bg-navy-900/80 overflow-hidden shadow-panel">
        <div className="px-4 py-3 bg-navy-950/75 border-b border-slate-800 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <FileSearch className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-white">
              Inventoried Evidence Files ({files.length})
            </h3>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex p-0.5 rounded-lg bg-navy-900 border border-slate-700/70">
              {(
                [
                  ["all", `All (${files.length})`],
                  ["documents", "Documents"],
                  ["images", "Images"],
                  ["transactions", "Transactions"],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setEvidenceFilter(key)}
                  className={`px-2.5 py-1 rounded-md text-[11px] font-medium transition-colors ${
                    evidenceFilter === key
                      ? "bg-forensic-blue text-white"
                      : "text-slate-400 hover:text-slate-100"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>

            <Button
              variant="ghost"
              size="sm"
              leftIcon={<RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />}
              onClick={() => void loadWorkspace()}
            >
              Refresh
            </Button>
          </div>
        </div>

        {isLoading ? (
          <div className="p-8 text-center text-xs font-mono text-forensic-cyan">
            Loading case evidence inventory...
          </div>
        ) : filteredFiles.length === 0 ? (
          <div className="p-8 text-center space-y-2">
            <p className="text-sm font-semibold text-white">
              {files.length === 0 ? "Folder assigned, not scanned yet" : "No files match this filter"}
            </p>
            <p className="text-xs text-slate-400">
              {files.length === 0 ? (
                <>
                  Click <strong>Scan Folder</strong> to compute read-only SHA-256 hashes and inventory supported files without modifying or auto-parsing anything.
                </>
              ) : (
                "Switch to All to inspect every evidence file in this case."
              )}
            </p>
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="border-b border-slate-800 bg-navy-950/60 text-[11px] uppercase tracking-wider text-slate-400 font-mono">
                  <th className="py-2.5 px-3">Use</th>
                  <th className="py-2.5 px-3">File &amp; Path</th>
                  <th className="py-2.5 px-3">Size</th>
                  <th className="py-2.5 px-3">SHA-256 Digest</th>
                  <th className="py-2.5 px-3">Category</th>
                  <th className="py-2.5 px-3">Status</th>
                  <th className="py-2.5 px-3">Parsed / Rejected</th>
                  <th className="py-2.5 px-3 text-right">Summary</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {filteredFiles.map((file) => {
                  const isUnsupported = file.processing_status === "unsupported";
                  const activeCat = file.confirmed_category ?? file.detected_category;
                  const extLabel = file.file_extension.replace(".", "").toUpperCase() || "FILE";
                  const extColor =
                    extLabel === "PDF"
                      ? "bg-red-500/20 text-red-300 border-red-500/40"
                      : extLabel === "CSV" || extLabel === "XLSX" || extLabel === "XLS"
                        ? "bg-emerald-500/20 text-emerald-300 border-emerald-500/40"
                        : extLabel === "PNG" || extLabel === "JPG" || extLabel === "JPEG"
                          ? "bg-cyan-500/20 text-cyan-300 border-cyan-500/40"
                          : "bg-blue-500/20 text-blue-300 border-blue-500/40";
                  return (
                    <tr key={file.id} className="hover:bg-forensic-blue/10 transition-colors">
                      <td className="py-3 px-3">
                        <input
                          type="checkbox"
                          aria-label={`Select ${file.original_filename}`}
                          checked={file.is_selected}
                          disabled={isUnsupported}
                          onChange={(e) =>
                            void handleUpdateFile(file.id, {
                              is_selected: e.target.checked,
                            })
                          }
                          className="accent-forensic-blue"
                        />
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-start gap-2.5">
                          <span
                            className={`px-1.5 py-1 rounded border text-[9.5px] font-mono font-bold shrink-0 ${extColor}`}
                          >
                            {extLabel.slice(0, 4)}
                          </span>
                          <div className="min-w-0 max-w-[220px]">
                            <div className="font-medium text-white truncate" title={file.original_filename}>
                              {file.original_filename}
                            </div>
                            <div className="text-[10.5px] font-mono text-slate-400 truncate" title={file.relative_path}>
                              {file.relative_path}
                            </div>
                            {file.ocr_recommended && (
                              <span className="inline-block mt-0.5 text-[10px] font-mono text-amber-300">
                                OCR recommended ({file.ocr_status ?? "pending"})
                              </span>
                            )}
                          </div>
                        </div>
                      </td>
                      <td className="py-3 px-3 font-mono text-slate-300 whitespace-nowrap">
                        {formatBytes(file.file_size_bytes)}
                      </td>
                      <td className="py-3 px-3 font-mono">
                        <div
                          className="text-[11px] text-forensic-cyan"
                          title={file.sha256_hash}
                        >
                          {file.sha256_hash.slice(0, 14)}…
                        </div>
                        <Badge tone={statusBadgeTone(file.integrity_status)} mono>
                          {file.integrity_status}
                        </Badge>
                      </td>
                      <td className="py-3 px-3">
                        {isUnsupported ? (
                          <Badge tone="critical" mono>
                            UNSUPPORTED
                          </Badge>
                        ) : (
                          <select
                            aria-label={`Category for ${file.original_filename}`}
                            value={activeCat}
                            onChange={(e) =>
                              void handleUpdateFile(file.id, {
                                confirmed_category: e.target
                                  .value as EvidenceCategory,
                              })
                            }
                            className="h-8 px-2 text-xs bg-navy-950 border border-slate-700 rounded-md text-slate-100 focus:border-forensic-cyan focus:outline-none"
                          >
                            {EDITABLE_CATEGORIES.map((opt) => (
                              <option key={opt.value} value={opt.value} className="bg-navy-900">
                                {opt.label}
                              </option>
                            ))}
                          </select>
                        )}
                      </td>
                      <td className="py-3 px-3">
                        <Badge tone={statusBadgeTone(file.processing_status)} mono>
                          {file.processing_status}
                        </Badge>
                        {file.error_message && (
                          <p className="text-[10px] text-red-400 mt-1 max-w-[180px] truncate" title={file.error_message}>
                            {file.error_message}
                          </p>
                        )}
                      </td>
                      <td className="py-3 px-3 font-mono whitespace-nowrap text-slate-300">
                        <span className="text-white font-semibold">
                          {file.parsed_rows_count}
                        </span>{" "}
                        /{" "}
                        <span className={file.rejected_rows_count > 0 ? "text-red-400 font-semibold" : "text-slate-400"}>
                          {file.rejected_rows_count}
                        </span>
                        <div className="text-[10px] text-slate-400">
                          {file.total_rows_read} total read
                        </div>
                      </td>
                      <td className="py-3 px-3 text-right">
                        <Button
                          variant="secondary"
                          size="sm"
                          leftIcon={<Eye className="h-3 w-3 text-forensic-cyan" aria-hidden="true" />}
                          onClick={() => void handleOpenImportReport(file.id)}
                        >
                          Report
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Parsed Evidence Preview with Source References */}
      <div className="rounded-xl border border-slate-700/60 bg-navy-900/80 overflow-hidden shadow-panel">
        <div className="px-4 py-3 bg-navy-950/75 border-b border-slate-800 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Database className="h-4 w-4 text-forensic-cyan" aria-hidden="true" />
            <h3 className="text-sm font-semibold text-white">
              Parsed Evidence Records (Source-Linked)
            </h3>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {(
              [
                ["cdr", "CDR"],
                ["ipdr", "IPDR"],
                ["caf", "CAF"],
                ["bank", "Bank"],
                ["documents", "Documents / OCR"],
              ] as Array<[ParsedRecordType, string]>
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setRecordTab(key)}
                className={`px-3 py-1 rounded-md text-xs font-medium transition-colors ${
                  recordTab === key
                    ? "bg-forensic-blue text-white shadow-glow"
                    : "bg-navy-900 border border-slate-700 text-slate-300 hover:text-white hover:border-forensic-cyan/50"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
        </div>

        <div className="p-4">
          {recordsLoading ? (
            <p className="text-xs font-mono text-forensic-cyan">Loading parsed records...</p>
          ) : !recordsPage || recordsPage.items.length === 0 ? (
            <p className="text-xs text-slate-400 italic">
              No parsed {recordTab.toUpperCase()} records in this case yet.
            </p>
          ) : (
            <div className="space-y-2.5">
              <p className="text-[11px] font-mono text-slate-400">
                Showing {recordsPage.items.length} of {recordsPage.total_count} record(s)
              </p>
              <div className="overflow-x-auto border border-slate-800 rounded-lg bg-navy-950/60">
                <table className="w-full text-left border-collapse text-xs text-slate-200">
                  <thead>
                    <tr className="border-b border-slate-800 bg-navy-950 text-[11px] font-mono text-slate-400">
                      <th className="py-2.5 px-3">Source Ref</th>
                      {recordTab === "cdr" && (
                        <>
                          <th className="py-2.5 px-3">Calling</th>
                          <th className="py-2.5 px-3">Called</th>
                          <th className="py-2.5 px-3">Timestamp</th>
                          <th className="py-2.5 px-3">Dur(s)</th>
                          <th className="py-2.5 px-3">IMEI / Cell</th>
                        </>
                      )}
                      {recordTab === "ipdr" && (
                        <>
                          <th className="py-2.5 px-3">Source IP</th>
                          <th className="py-2.5 px-3">Dest IP</th>
                          <th className="py-2.5 px-3">Public IP / NAT</th>
                          <th className="py-2.5 px-3">Bytes</th>
                        </>
                      )}
                      {recordTab === "caf" && (
                        <>
                          <th className="py-2.5 px-3">MSISDN</th>
                          <th className="py-2.5 px-3">Subscriber</th>
                          <th className="py-2.5 px-3">SIM ICCID</th>
                          <th className="py-2.5 px-3">Operator / Circle</th>
                        </>
                      )}
                      {recordTab === "bank" && (
                        <>
                          <th className="py-2.5 px-3">Date</th>
                          <th className="py-2.5 px-3">Narration</th>
                          <th className="py-2.5 px-3">Debit</th>
                          <th className="py-2.5 px-3">Credit</th>
                          <th className="py-2.5 px-3">Balance</th>
                        </>
                      )}
                      {recordTab === "documents" && (
                        <>
                          <th className="py-2.5 px-3">Method &amp; Review</th>
                          <th className="py-2.5 px-3">Confidence</th>
                          <th className="py-2.5 px-3">
                            <div className="flex items-center justify-between gap-2">
                              <span>Extracted Text Preview</span>
                              <label className="inline-flex items-center gap-1.5 font-normal text-[11px] cursor-pointer text-slate-300">
                                <input
                                  type="checkbox"
                                  checked={lowConfidenceOnly}
                                  onChange={(e) => {
                                    const next = e.target.checked;
                                    setLowConfidenceOnly(next);
                                    void loadParsedRecords("documents", next);
                                  }}
                                  className="accent-forensic-blue"
                                />
                                Low confidence only
                              </label>
                            </div>
                          </th>
                        </>
                      )}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {recordsPage.items.map((item) => (
                      <tr key={String(item.id)} className="hover:bg-forensic-blue/10">
                        <td
                          className="py-2.5 px-3 font-mono text-[10.5px] text-forensic-cyan max-w-[200px] truncate"
                          title={String(item.raw_reference ?? "")}
                        >
                          {String(item.raw_reference ?? "")}
                        </td>
                        {recordTab === "cdr" && (
                          <>
                            <td className="py-2.5 px-3 font-mono">{String(item.calling_number ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.called_number ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.call_datetime_raw ?? item.call_datetime ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.duration_seconds ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono text-[11px]">
                              {String(item.imei ?? "—")} / {String(item.cell_id ?? "—")}
                            </td>
                          </>
                        )}
                        {recordTab === "ipdr" && (
                          <>
                            <td className="py-2.5 px-3 font-mono">{String(item.source_ip ?? "—")}{item.source_port ? `:${item.source_port}` : ""}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.destination_ip ?? "—")}{item.destination_port ? `:${item.destination_port}` : ""}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.public_ip ?? "—")} ({String(item.nat_info ?? "—")})</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.data_volume_bytes ?? "—")}</td>
                          </>
                        )}
                        {recordTab === "caf" && (
                          <>
                            <td className="py-2.5 px-3 font-mono">{String(item.msisdn ?? "—")}</td>
                            <td className="py-2.5 px-3">{String(item.subscriber_name ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.sim_iccid ?? "—")}</td>
                            <td className="py-2.5 px-3">{String(item.operator_name ?? "—")} / {String(item.circle_name ?? "—")}</td>
                          </>
                        )}
                        {recordTab === "bank" && (
                          <>
                            <td className="py-2.5 px-3 font-mono">{String(item.transaction_date_raw ?? item.transaction_date ?? "—")}</td>
                            <td className="py-2.5 px-3 max-w-[260px] truncate">{String(item.narration ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono text-red-400">{String(item.debit_amount ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono text-emerald-400">{String(item.credit_amount ?? "—")}</td>
                            <td className="py-2.5 px-3 font-mono">{String(item.balance_amount ?? "—")}</td>
                          </>
                        )}
                        {recordTab === "documents" && (
                          <>
                            <td className="py-2.5 px-3 font-mono">
                              <div className="flex flex-wrap items-center gap-1.5">
                                <span>{String(item.extraction_method ?? "")}</span>
                                {item.extraction_method === "tesseract_ocr" && (
                                  <Badge
                                    tone={
                                      item.review_status === "pending_review" ||
                                      item.review_status === "rejected_unusable"
                                        ? "critical"
                                        : item.review_status === "corrected" ||
                                            item.review_status === "approved"
                                          ? "accent"
                                          : "ivory"
                                    }
                                  >
                                    {String(item.review_status ?? "ocr")}
                                  </Badge>
                                )}
                              </div>
                            </td>
                            <td className="py-2.5 px-3 font-mono">
                              <div className="flex items-center gap-1.5">
                                <span>
                                  {item.ocr_confidence != null
                                    ? `${String(item.ocr_confidence)}%`
                                    : "—"}
                                </span>
                                {Boolean(item.is_low_confidence) && (
                                  <Badge tone="critical">LOW</Badge>
                                )}
                              </div>
                            </td>
                            <td className="py-2.5 px-3 max-w-[360px]">
                              <div className="flex items-center justify-between gap-2">
                                <span className="truncate">
                                  {String(
                                    item.review_status === "corrected" &&
                                      item.reviewed_text
                                      ? item.reviewed_text
                                      : (item.extracted_text ?? ""),
                                  )}
                                </span>
                                {item.extraction_method === "tesseract_ocr" && (
                                  <Button
                                    type="button"
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => handleOpenOcrReview(item)}
                                  >
                                    Review
                                  </Button>
                                )}
                              </div>
                            </td>
                          </>
                        )}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Explicit Confirmation Modal Before Parsing (portaled to body so parent scroll/transforms never push buttons off-fold) */}
      {showConfirmParseModal &&
        createPortal(
          <div
            role="dialog"
            aria-modal="true"
            className="fixed inset-0 z-[100] bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
          >
            <div className="w-full max-w-md max-h-[85vh] overflow-y-auto bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated">
              <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
                <h2 className="text-sm font-bold">Confirm Evidence Parsing</h2>
                <button
                  type="button"
                  aria-label="Close parse confirmation"
                  onClick={() => setShowConfirmParseModal(false)}
                  className="text-slate-400 hover:text-white"
                >
                  <X className="h-4 w-4" />
                </button>
              </header>
              <div className="p-5 space-y-4 text-xs">
                <div className="flex items-start gap-2.5 p-3 rounded-lg bg-navy-900 border border-slate-700/70">
                  <CheckCircle2 className="h-4 w-4 text-forensic-cyan shrink-0 mt-0.5" />
                  <div className="space-y-1">
                    <p className="font-semibold text-white">
                      Ready to parse {selectedSupportedFiles.length} confirmed file(s)
                    </p>
                    <p className="text-slate-400">
                      Each file undergoes SHA-256 verification immediately before parsing. Original evidence files remain untouched and read-only, and rejected rows are recorded explicitly.
                    </p>
                  </div>
                </div>
                <div className="max-h-36 overflow-y-auto space-y-1 text-[11px] font-mono bg-navy-950 p-3 border border-slate-800 rounded-lg">
                  {selectedSupportedFiles.map((f) => (
                    <div key={f.id} className="flex justify-between gap-2">
                      <span className="truncate text-slate-200">{f.original_filename}</span>
                      <span className="text-forensic-cyan uppercase">
                        {f.confirmed_category ?? f.detected_category}
                      </span>
                    </div>
                  ))}
                </div>
                <div className="flex justify-end gap-2">
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => setShowConfirmParseModal(false)}
                  >
                    Cancel
                  </Button>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    isLoading={isProcessing}
                    onClick={() => void handleConfirmProcess()}
                  >
                    Confirm &amp; Start Parsing
                  </Button>
                </div>
              </div>
            </div>
          </div>,
          document.body,
        )}

      {/* Explicit Optional OCR Modal */}
      {showConfirmOcrModal && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4 overflow-y-auto"
        >
          <div className="w-full max-w-md max-h-[90vh] overflow-y-auto my-auto bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated">
            <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold">Run Optional Local OCR</h2>
              <button
                type="button"
                aria-label="Close OCR modal"
                onClick={() => setShowConfirmOcrModal(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <div className="p-5 space-y-4 text-xs">
              <p className="text-slate-300 leading-relaxed">
                OCR is optional and runs locally via Tesseract without modifying original PDFs or images. Extracted text is stored separately in the case database.
              </p>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1.5">
                  Tesseract Language Pack
                </label>
                <select
                  value={ocrLanguage}
                  onChange={(e) => setOcrLanguage(e.target.value)}
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700 rounded-md text-xs text-white"
                >
                  <option value="eng">English (eng)</option>
                  <option value="tam+eng">Tamil + English (tam+eng)</option>
                </select>
              </div>
              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setShowConfirmOcrModal(false)}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  isLoading={isRunningOcr}
                  onClick={() => void handleConfirmOcr()}
                >
                  Run OCR on {ocrEligibleFiles.length} File(s)
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Investigator OCR Confidence Review Modal (FR-6.4) */}
      {reviewingOcrItem && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-lg bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold">
                Review OCR Extract — {String(reviewingOcrItem.raw_reference ?? "")}
              </h2>
              <button
                type="button"
                aria-label="Close OCR review modal"
                onClick={() => setReviewingOcrItem(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <div className="p-5 space-y-3 text-xs">
              <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                <span>
                  Confidence:{" "}
                  {reviewingOcrItem.ocr_confidence != null
                    ? `${String(reviewingOcrItem.ocr_confidence)}%`
                    : "unknown"}
                </span>
                {Boolean(reviewingOcrItem.is_low_confidence) && (
                  <Badge tone="critical">LOW CONFIDENCE</Badge>
                )}
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  Raw OCR Text (Preserved Unaltered)
                </label>
                <pre className="p-3 bg-navy-950 border border-slate-800 rounded-lg max-h-28 overflow-y-auto whitespace-pre-wrap text-[11px] text-slate-200">
                  {String(reviewingOcrItem.extracted_text ?? "(empty)")}
                </pre>
              </div>
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  Investigator Review Decision
                </label>
                <select
                  value={ocrReviewDecision}
                  onChange={(e) =>
                    setOcrReviewDecision(e.target.value as OcrReviewDecision)
                  }
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700 rounded-md text-xs text-white"
                >
                  <option value="approved">Approve Raw OCR Text</option>
                  <option value="corrected">
                    Save Corrected Transcription (Keep Original Intact)
                  </option>
                  <option value="rejected_unusable">
                    Mark Illegible / Exclude From Chat Facts
                  </option>
                </select>
              </div>
              {ocrReviewDecision === "corrected" && (
                <div>
                  <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                    Verified Transcription
                  </label>
                  <textarea
                    rows={3}
                    value={ocrCorrectedText}
                    onChange={(e) => setOcrCorrectedText(e.target.value)}
                    className="w-full p-2.5 bg-navy-950 border border-slate-700 rounded-md text-xs text-white"
                  />
                </div>
              )}
              <div>
                <label className="block text-[11px] font-semibold text-slate-300 mb-1">
                  Review Notes (Optional)
                </label>
                <input
                  type="text"
                  value={ocrReviewNotes}
                  onChange={(e) => setOcrReviewNotes(e.target.value)}
                  placeholder="e.g. Verified serial number visually against original scan"
                  className="w-full h-9 px-3 bg-navy-950 border border-slate-700 rounded-md text-xs text-white placeholder:text-slate-500"
                />
              </div>
              <div className="flex justify-end gap-2 pt-1">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => setReviewingOcrItem(null)}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  isLoading={isSubmittingOcrReview}
                  onClick={() => void handleSubmitOcrReview()}
                >
                  Save Review
                </Button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* File Import & Rejection Report Modal (FR-5.6) */}
      {activeReport && (
        <div
          role="dialog"
          aria-modal="true"
          className="fixed inset-0 z-50 bg-navy-950/80 backdrop-blur-sm flex items-center justify-center p-4"
        >
          <div className="w-full max-w-2xl bg-navy-800 text-slate-100 border border-slate-700 rounded-xl shadow-elevated overflow-hidden">
            <header className="px-5 py-3.5 bg-navy-950 text-white border-b border-slate-800 flex items-center justify-between">
              <h2 className="text-sm font-bold">
                Import Summary &amp; Integrity Report — {activeReport.file.original_filename}
              </h2>
              <button
                type="button"
                aria-label="Close import report"
                onClick={() => setActiveReport(null)}
                className="text-slate-400 hover:text-white"
              >
                <X className="h-4 w-4" />
              </button>
            </header>
            <div className="p-5 space-y-4 text-xs max-h-[75vh] overflow-y-auto">
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 bg-navy-900 p-3.5 rounded-lg border border-slate-700/70">
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-mono">Rows Read</span>
                  <strong className="text-sm font-mono text-white">{activeReport.file.total_rows_read}</strong>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-mono">Parsed Rows</span>
                  <strong className="text-sm font-mono text-emerald-400">{activeReport.file.parsed_rows_count}</strong>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-mono">Rejected Rows</span>
                  <strong className="text-sm font-mono text-red-400">{activeReport.file.rejected_rows_count}</strong>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px] uppercase font-mono">Header Row</span>
                  <strong className="text-sm font-mono text-forensic-cyan">{activeReport.file.detected_header_row ?? "N/A"}</strong>
                </div>
              </div>

              <div className="bg-navy-950 p-3.5 rounded-lg border border-slate-800 space-y-1 font-mono text-[11px] text-slate-200 break-all">
                <div>SHA-256: <span className="text-forensic-cyan">{activeReport.file.sha256_hash}</span></div>
                <div>Integrity: {activeReport.file.integrity_status.toUpperCase()}</div>
              </div>

              {activeReport.file.warnings_json && activeReport.file.warnings_json.length > 0 && (
                <div className="bg-amber-950/35 p-3 rounded-lg border border-amber-500/40 space-y-1">
                  <div className="font-semibold text-amber-300 flex items-center gap-1.5">
                    <AlertTriangle className="h-3.5 w-3.5 text-amber-400" />
                    Warnings
                  </div>
                  <ul className="list-disc pl-5 space-y-0.5 text-amber-100">
                    {activeReport.file.warnings_json.map((w, i) => (
                      <li key={i}>{w}</li>
                    ))}
                  </ul>
                </div>
              )}

              <div className="space-y-2">
                <h3 className="font-semibold text-white">
                  Rejected Rows Detail ({activeReport.rejected_rows.length})
                </h3>
                {activeReport.rejected_rows.length === 0 ? (
                  <p className="text-slate-400 italic">
                    Zero rows rejected for this file.
                  </p>
                ) : (
                  <div className="border border-slate-700/70 rounded-lg bg-navy-950 overflow-x-auto">
                    <table className="w-full text-left border-collapse text-[11px]">
                      <thead>
                        <tr className="border-b border-slate-800 bg-navy-900 font-mono text-slate-400">
                          <th className="py-2 px-2.5">Row/Page</th>
                          <th className="py-2 px-2.5">Reason Code</th>
                          <th className="py-2 px-2.5">Detail</th>
                          <th className="py-2 px-2.5">Raw Excerpt</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80 text-slate-200">
                        {activeReport.rejected_rows.map((r) => (
                          <tr key={r.id}>
                            <td className="py-2 px-2.5 font-mono whitespace-nowrap">
                              {r.source_page_number ? `p.${r.source_page_number} ` : ""}
                              r.{r.source_row_number}
                            </td>
                            <td className="py-2 px-2.5 font-mono text-red-400">{r.reason_code}</td>
                            <td className="py-2 px-2.5">{r.reason_detail}</td>
                            <td className="py-2 px-2.5 font-mono max-w-[220px] truncate">{r.raw_excerpt}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
