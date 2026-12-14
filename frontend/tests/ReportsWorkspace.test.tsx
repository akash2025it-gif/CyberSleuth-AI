import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ReportsWorkspaceView } from "../src/components/reports/ReportsWorkspaceView";
import { AuditLogView } from "../src/components/admin/AuditLogView";

describe("Milestone 7 ReportsWorkspaceView & AuditLogView", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("validates missing fields, previews, confirms generation, and lists immutable versions", async () => {
    const createdDocs: Array<Record<string, unknown>> = [];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.includes("/api/v1/cases?") || url.endsWith("/api/v1/cases")) {
        return new Response(
          JSON.stringify({
            total: 1,
            page: 1,
            page_size: 8,
            total_pages: 1,
            items: [
              {
                id: "case-m7",
                crime_number: "FIR-2026-M7",
                title: "Telecom Fraud",
                police_station: "Cyber PS",
                district: "Chennai",
                incident_date: "2026-09-12",
                description: "M7 test case",
                status: "active",
                evidence_folder_path: null,
                reopened_count: 0,
                created_at: "2026-12-14T10:00:00Z",
                updated_at: "2026-12-14T10:00:00Z",
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/v1/cases/case-m7/reports") && method === "GET") {
        return new Response(JSON.stringify(createdDocs), { status: 200 });
      }
      if (url.endsWith("/api/v1/cases/case-m7/reports/preview") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}"));
        const missing = body.officer_designation
          ? []
          : [
              {
                field_name: "officer_designation",
                label: "Investigating Officer Rank / Designation",
                required: true,
              },
            ];
        return new Response(
          JSON.stringify({
            case_id: "case-m7",
            crime_number: "FIR-2026-M7",
            document_type: "investigation_report",
            output_format: "pdf",
            suggested_title: "Investigation Report — FIR-2026-M7",
            next_version_number: 1,
            missing_fields: missing,
            ready_to_generate: missing.length === 0,
            preview_text: "## Case Executive Summary\n- [cdr.csv:row:2]",
            citations: [],
            source_evidence_hashes: [],
            mandatory_disclaimer: "Investigation support only; never proof of guilt.",
            email_sending_disabled_notice: null,
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/v1/cases/case-m7/reports/generate") && method === "POST") {
        const body = JSON.parse(String(init?.body ?? "{}"));
        expect(body.confirm_generation).toBe(true);
        const doc = {
          id: "doc-1",
          case_id: "case-m7",
          created_by_id: "io-1",
          document_type: "investigation_report",
          output_format: "pdf",
          version_number: 1,
          title: "Investigation Report — FIR-2026-M7",
          language: "en",
          relative_output_path: "FIR-2026-M7_investigation_report_v1.pdf",
          output_sha256_hash: "a".repeat(64),
          source_evidence_hashes_json: [],
          citations_json: [],
          missing_fields_json: [],
          confirmed_by_officer: true,
          created_at: "2026-12-14T10:05:00Z",
        };
        createdDocs.push(doc);
        return new Response(JSON.stringify(doc), { status: 201 });
      }
      return new Response(JSON.stringify({ detail: `Unhandled ${url}` }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(<ReportsWorkspaceView token="tok-io" onOpenCases={vi.fn()} />);

    await waitFor(() => {
      expect(screen.getByText(/FIR-2026-M7 — Telecom Fraud/i)).toBeInTheDocument();
    });

    // Preview with missing officer designation shows warning
    fireEvent.click(screen.getByRole("button", { name: /Preview & Validate Fields/i }));
    expect(await screen.findByText(/Missing Fields Detected Before Generation/i)).toBeInTheDocument();

    // Fill Officer Rank / Designation and re-preview
    fireEvent.change(
      screen.getByPlaceholderText(/Inspector of Police, Cyber Crime Wing/i),
      { target: { value: "Inspector of Police" } },
    );
    fireEvent.click(screen.getByRole("button", { name: /Preview & Validate Fields/i }));

    const genBtn = await screen.findByRole("button", { name: /Confirm & Generate v1 \(PDF\)/i });
    expect(genBtn).toBeEnabled();
    fireEvent.click(genBtn);

    expect(await screen.findByText("FIR-2026-M7_investigation_report_v1.pdf")).toBeInTheDocument();
  });

  it("verifies audit hash chain and exports JSON in AuditLogView", async () => {
    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === "string" ? input : input.toString();
      const method = (init?.method ?? "GET").toUpperCase();
      if (url.includes("/api/v1/admin/audit-logs?") && method === "GET") {
        return new Response(
          JSON.stringify([
            {
              id: "aud-1",
              sequence_no: 1,
              actor_username: "admin",
              actor_role: "administrator",
              action: "DOCUMENT_GENERATED",
              resource_type: "generated_document",
              resource_id: "doc-1",
              outcome: "success",
              entry_hash: "b".repeat(64),
              created_at: "2026-12-14T10:05:00Z",
            },
          ]),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/v1/admin/audit-logs/verify")) {
        return new Response(
          JSON.stringify({
            total_entries: 1,
            chain_valid: true,
            broken_sequence_no: null,
            reason: "All 1 audit ledger entries passed SHA-256 chain verification.",
            verified_at: "2026-12-14T10:06:00Z",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/api/v1/admin/audit-logs/export") && method === "POST") {
        return new Response(
          JSON.stringify({
            filename: "audit_export_test.json",
            export_format: "json",
            record_count: 1,
            export_sha256: "c".repeat(64),
            chain_verified: true,
            content: '{"entries":[]}',
          }),
          { status: 200 },
        );
      }
      return new Response(JSON.stringify({ detail: `Unhandled ${url}` }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);
    if (!URL.createObjectURL) {
      Object.defineProperty(URL, "createObjectURL", { value: vi.fn(() => "blob:mock"), writable: true });
    }
    if (!URL.revokeObjectURL) {
      Object.defineProperty(URL, "revokeObjectURL", { value: vi.fn(), writable: true });
    }

    render(<AuditLogView token="tok-admin" />);
    expect(await screen.findByText("DOCUMENT_GENERATED")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Verify Hash Chain/i }));
    expect(
      await screen.findByText(/All 1 audit ledger entries passed SHA-256 chain verification/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Export JSON/i }));
    expect(await screen.findByText(/Exported 1 entries to audit_export_test.json/i)).toBeInTheDocument();
  });
});
