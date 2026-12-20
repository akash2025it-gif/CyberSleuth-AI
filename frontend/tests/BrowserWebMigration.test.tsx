import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../src/App";
import { CaseEvidenceWorkspace } from "../src/components/evidence/CaseEvidenceWorkspace";
import * as api from "../src/lib/api";
import {
  COOKIE_SESSION_SENTINEL,
  getApiBaseUrl,
  getCsrfTokenFromCookie,
  isBrowserWebMode,
  isDesktopElectronMode,
} from "../src/lib/runtime";

describe("Stage 3 Browser Web Migration", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    window.sessionStorage?.clear?.();
    window.localStorage?.clear?.();
    delete (window as unknown as { cybersleuth?: unknown }).cybersleuth;
    window.history.replaceState(null, "", "/");
  });

  it("detects browser vs Electron desktop mode and reads CSRF cookie cleanly", () => {
    expect(isBrowserWebMode()).toBe(true);
    expect(isDesktopElectronMode()).toBe(false);
    expect(getApiBaseUrl()).toBe("");

    document.cookie = "cs_csrf=test_csrf_val_123; path=/";
    expect(getCsrfTokenFromCookie()).toBe("test_csrf_val_123");

    (window as unknown as { cybersleuth: unknown }).cybersleuth = {
      getRuntimeInfo: vi.fn(),
      selectEvidenceFolder: vi.fn(),
    };
    expect(isDesktopElectronMode()).toBe(true);
    expect(getApiBaseUrl()).toBe("http://127.0.0.1:8741");
  });

  it("authenticates via HttpOnly cookie without storing secrets in Web Storage and protects routes", async () => {
    window.history.replaceState(null, "", "/admin/audit");

    vi.spyOn(api, "fetchSetupStatus").mockResolvedValue({
      requires_initial_setup: false,
      database_status: "connected",
      offline_mode: true,
    });
    vi.spyOn(api, "fetchSystemHealth").mockResolvedValue({
      service: "cybersleuth-api",
      version: "0.1.0",
      status: "ok",
      offline_mode: true,
      database_status: "connected",
      model_status: "not_installed",
      active_model_filename: "none",
      timestamp_utc: new Date().toISOString(),
    });

    // Simulate an Investigating Officer refreshing directly on /admin/audit
    vi.spyOn(api, "fetchSessionState").mockResolvedValue({
      user: {
        id: "u-io-1",
        username: "io_browser",
        full_name: "Inspector Browser",
        badge_number: "IO-99",
        rank_title: "Inspector",
        role: "investigating_officer",
        permissions: ["case:manage", "evidence:operations"],
        is_active: true,
        last_login_at: null,
        created_at: new Date().toISOString(),
      },
      session: {
        session_id: "sess-1",
        is_locked: false,
        inactivity_timeout_minutes: 30,
        last_activity_at: new Date().toISOString(),
        expires_at: new Date(Date.now() + 3600_000).toISOString(),
      },
    });
    vi.spyOn(api, "fetchIoCommandCentre").mockResolvedValue({
      active_investigations_count: 1,
      total_cases_count: 1,
      pending_evidence_reviews_count: 0,
      processing_warnings_count: 0,
      recent_reports_count: 0,
      recent_cases: [],
      pending_evidence_items: [],
      recent_activities: [],
      system_readiness: {
        database_status: "connected",
        offline_mode: true,
        model_status: "not_installed",
        active_model_filename: "none",
        inactivity_timeout_minutes: 30,
      },
    });

    render(<App />);

    // Unauthorized role route blocks IO from /admin/audit
    await waitFor(() => {
      expect(
        screen.getByText(/Unauthorized Access Restricted/i),
      ).toBeInTheDocument();
    });
    // Zero auth tokens persisted in Web Storage in browser mode
    expect(window.sessionStorage?.getItem?.("cybersleuth_session_token") ?? null).toBeNull();
    expect(window.localStorage?.getItem?.("cybersleuth_session_token") ?? null).toBeNull();
  });

  it("supports browser drag-and-drop upload, async job polling, and failed job retry", async () => {
    const uploadedFile = {
      id: "ev-up-1",
      case_id: "case-web-1",
      relative_path: "uploads/abc_cdr.csv",
      original_filename: "cdr_browser.csv",
      file_extension: ".csv",
      file_size_bytes: 512,
      sha256_hash: "a".repeat(64),
      integrity_status: "verified" as const,
      detected_category: "cdr" as const,
      confirmed_category: "cdr" as const,
      processing_status: "inventoried" as const,
      is_selected: true,
      detected_header_row: 0,
      total_rows_read: 0,
      parsed_rows_count: 0,
      rejected_rows_count: 0,
      warning_count: 0,
      warnings_json: null,
      parser_metadata_json: null,
      ocr_recommended: false,
      ocr_status: null,
      error_message: null,
      discovered_at: new Date().toISOString(),
      verified_at: new Date().toISOString(),
      last_parsed_at: null,
      intake_source: "web_upload",
      storage_backend: "private_local",
    };

    const listFilesMock = vi
      .spyOn(api, "listEvidenceFilesApi")
      .mockResolvedValueOnce([])
      .mockResolvedValue([uploadedFile]);

    const failedJob = {
      id: "job-web-1",
      case_id: "case-web-1",
      initiated_by_id: "u-io-1",
      job_type: "parse",
      status: "failed",
      selected_file_ids_json: ["ev-up-1"],
      completed_file_ids_json: [],
      last_checkpoint_file_id: null,
      total_files: 1,
      completed_files: 0,
      failed_files: 1,
      total_rows_read: 0,
      total_parsed_rows: 0,
      total_rejected_rows: 0,
      total_warnings: 1,
      progress_percent: 100,
      current_file_name: null,
      retry_count: 0,
      error_summary: "Transient parse error",
      started_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      completed_at: new Date().toISOString(),
    };

    const listJobsMock = vi
      .spyOn(api, "listProcessingJobsApi")
      .mockResolvedValue([failedJob]);
    vi.spyOn(api, "fetchParsedRecordsApi").mockResolvedValue({
      record_type: "cdr",
      total_count: 0,
      page: 1,
      page_size: 25,
      items: [],
    });

    vi.spyOn(api, "uploadEvidenceFilesApi").mockResolvedValue({
      case_id: "case-web-1",
      uploaded_files: [uploadedFile],
      skipped_duplicates: [],
      rejected_files: [{ filename: "bad.exe", reason: "Executable prohibited", sha256_hash: null }],
    });

    vi.spyOn(api, "retryProcessingJobApi").mockResolvedValue({
      ...failedJob,
      status: "queued",
      progress_percent: 0,
      retry_count: 1,
    });
    vi.spyOn(api, "getProcessingJobStatusApi").mockResolvedValue({
      ...failedJob,
      status: "completed",
      completed_files: 1,
      failed_files: 0,
      total_rows_read: 10,
      total_parsed_rows: 10,
      progress_percent: 100,
      retry_count: 1,
      error_summary: null,
    });

    render(
      <CaseEvidenceWorkspace
        token={COOKIE_SESSION_SENTINEL}
        caseId="case-web-1"
        evidenceFolderPath={null}
        onAssignFolder={vi.fn()}
      />,
    );

    await waitFor(() => {
      expect(
        screen.getByText(/Upload Evidence Files to Private Case Storage/i),
      ).toBeInTheDocument();
    });

    const input = screen.getByLabelText(/Upload evidence files/i);
    const file = new File(["Caller,Callee\n9876543210,9123456780\n"], "cdr_browser.csv", {
      type: "text/csv",
    });
    fireEvent.change(input, { target: { files: [file] } });

    await waitFor(() => {
      expect(screen.getByText(/Uploaded 1 file\(s\) to private case storage/i)).toBeInTheDocument();
      expect(screen.getByText(/bad\.exe/i)).toBeInTheDocument();
    });

    expect(listFilesMock).toHaveBeenCalled();
    expect(listJobsMock).toHaveBeenCalled();

    // Retry failed job and poll until completed
    fireEvent.click(screen.getByRole("button", { name: /Retry Job/i }));
    await waitFor(() => {
      expect(screen.getByText(/Retried job completed/i)).toBeInTheDocument();
    });
  });
});
