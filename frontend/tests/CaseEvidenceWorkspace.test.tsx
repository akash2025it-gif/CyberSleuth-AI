import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CaseEvidenceWorkspace } from "../src/components/evidence/CaseEvidenceWorkspace";

describe("Milestone 4 CaseEvidenceWorkspace", () => {
  it("supports scan, category correction, explicit confirmation modal, and rejection report view", async () => {
    const baseFiles = [
      {
        id: "f-cdr",
        case_id: "case-1",
        relative_path: "airtel_cdr.csv",
        original_filename: "airtel_cdr.csv",
        file_extension: ".csv",
        file_size_bytes: 2048,
        sha256_hash: "a".repeat(64),
        integrity_status: "verified",
        detected_category: "cdr",
        confirmed_category: null,
        processing_status: "inventoried",
        is_selected: true,
        detected_header_row: 4,
        total_rows_read: 0,
        parsed_rows_count: 0,
        rejected_rows_count: 0,
        warning_count: 0,
        warnings_json: null,
        parser_metadata_json: null,
        ocr_recommended: false,
        ocr_status: "not_needed",
        error_message: null,
        discovered_at: "2026-12-09T10:00:00Z",
        verified_at: "2026-12-09T10:00:00Z",
        last_parsed_at: null,
      },
      {
        id: "f-exe",
        case_id: "case-1",
        relative_path: "unknown.exe",
        original_filename: "unknown.exe",
        file_extension: ".exe",
        file_size_bytes: 512,
        sha256_hash: "b".repeat(64),
        integrity_status: "verified",
        detected_category: "unsupported",
        confirmed_category: null,
        processing_status: "unsupported",
        is_selected: false,
        detected_header_row: null,
        total_rows_read: 0,
        parsed_rows_count: 0,
        rejected_rows_count: 0,
        warning_count: 0,
        warnings_json: null,
        parser_metadata_json: null,
        ocr_recommended: false,
        ocr_status: "not_needed",
        error_message: null,
        discovered_at: "2026-12-09T10:00:00Z",
        verified_at: "2026-12-09T10:00:00Z",
        last_parsed_at: null,
      },
    ];

    let processed = false;
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.endsWith("/evidence/files") && method === "GET") {
        const list = processed
          ? [
              {
                ...baseFiles[0],
                processing_status: "parsed_with_warnings",
                total_rows_read: 10,
                parsed_rows_count: 9,
                rejected_rows_count: 1,
                warning_count: 1,
                warnings_json: ["1 row(s) rejected during validation."],
              },
              baseFiles[1],
            ]
          : baseFiles;
        return new Response(JSON.stringify(list), { status: 200 });
      }
      if (url.endsWith("/evidence/jobs") && method === "GET") {
        return new Response(JSON.stringify([]), { status: 200 });
      }
      if (url.includes("/evidence/records/")) {
        return new Response(
          JSON.stringify({
            record_type: "cdr",
            total_count: processed ? 1 : 0,
            page: 1,
            page_size: 20,
            items: processed
              ? [
                  {
                    id: "rec-1",
                    evidence_file_id: "f-cdr",
                    source_row_number: 5,
                    source_sheet_name: "",
                    source_sha256_hash: "a".repeat(64),
                    calling_number: "9876543210",
                    called_number: "9123456789",
                    call_datetime_raw: "2026-12-01 10:00:00",
                    duration_seconds: 42,
                    imei: "356789012345678",
                    cell_id: "404-45-1",
                    raw_reference: "airtel_cdr.csv:row:5",
                  },
                ]
              : [],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/evidence/scan") && method === "POST") {
        return new Response(
          JSON.stringify({
            case_id: "case-1",
            folder_path: "D:\\Evidence\\CR-1",
            scanned_count: 2,
            supported_count: 1,
            unsupported_count: 1,
            integrity_mismatch_count: 0,
            missing_count: 0,
            warnings: [],
            files: baseFiles,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/evidence/files/f-cdr") && method === "PATCH") {
        return new Response(
          JSON.stringify({
            ...baseFiles[0],
            confirmed_category: "cdr",
            processing_status: "confirmed",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/evidence/process") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}"));
        expect(body.confirm_processing).toBe(true);
        processed = true;
        return new Response(
          JSON.stringify({
            id: "job-1",
            case_id: "case-1",
            initiated_by_id: "io-1",
            job_type: "parse",
            status: "completed_with_warnings",
            selected_file_ids_json: ["f-cdr"],
            completed_file_ids_json: ["f-cdr"],
            last_checkpoint_file_id: "f-cdr",
            total_files: 1,
            completed_files: 1,
            failed_files: 0,
            total_rows_read: 10,
            total_parsed_rows: 9,
            total_rejected_rows: 1,
            total_warnings: 1,
            error_summary: null,
            started_at: "2026-12-09T10:01:00Z",
            updated_at: "2026-12-09T10:01:02Z",
            completed_at: "2026-12-09T10:01:02Z",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/evidence/files/f-cdr/report")) {
        return new Response(
          JSON.stringify({
            file: {
              ...baseFiles[0],
              processing_status: "parsed_with_warnings",
              total_rows_read: 10,
              parsed_rows_count: 9,
              rejected_rows_count: 1,
              warning_count: 1,
              warnings_json: ["1 row(s) rejected during validation."],
            },
            rejected_rows: [
              {
                id: "rej-1",
                source_row_number: 8,
                source_page_number: null,
                source_sheet_name: "",
                reason_code: "INVALID_CALL_TIMESTAMP",
                reason_detail: "Unparseable call timestamp 'BAD_DATE'.",
                raw_excerpt: "9876543210,9123456789,BAD_DATE",
                created_at: "2026-12-09T10:01:01Z",
              },
            ],
          }),
          { status: 200 },
        );
      }

      return new Response(JSON.stringify({ detail: `Unhandled mock ${url}` }), {
        status: 404,
      });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <CaseEvidenceWorkspace
        token="tok-io"
        caseId="case-1"
        evidenceFolderPath="D:\Evidence\CR-1"
        onAssignFolder={vi.fn()}
      />,
    );

    expect((await screen.findAllByText("airtel_cdr.csv")).length).toBeGreaterThan(0);
    expect(screen.getAllByText("unknown.exe").length).toBeGreaterThan(0);
    expect(screen.getByLabelText("Select unknown.exe")).toBeDisabled();

    // Update category
    fireEvent.change(screen.getByLabelText("Category for airtel_cdr.csv"), {
      target: { value: "cdr" },
    });
    await waitFor(() => {
      expect(screen.getByText("confirmed")).toBeInTheDocument();
    });

    // Open confirmation dialog and confirm parse
    fireEvent.click(screen.getByRole("button", { name: /Process Selected/i }));
    expect(await screen.findByText("Confirm Evidence Parsing")).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: /Confirm & Start Parsing/i }),
    );

    expect(await screen.findByText("airtel_cdr.csv:row:5")).toBeInTheDocument();

    // Open Import & Rejection report modal
    const reportButtons = screen.getAllByRole("button", { name: /Report/i });
    fireEvent.click(reportButtons[0]);
    expect(await screen.findByText("INVALID_CALL_TIMESTAMP")).toBeInTheDocument();
  });
});
