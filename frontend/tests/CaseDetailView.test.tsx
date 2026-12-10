import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CaseDetailView } from "../src/components/cases/CaseDetailView";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const SAMPLE_DETAIL = {
  id: "case-1047",
  crime_number: "FIR-2026-1047",
  incident_date: "2026-11-28",
  police_station: "Central Cyber PS",
  district: "Chennai",
  title: "Online Financial Fraud",
  description: "Synthetic UPI & mule-account investigation.",
  status: "closed",
  assigned_officer_id: "u-1",
  evidence_folder_path: null,
  reopened_count: 0,
  closed_at: "2026-12-01T12:00:00Z",
  created_at: "2026-11-29T10:00:00Z",
  updated_at: "2026-12-01T12:00:00Z",
  activities: [
    {
      id: "act-1",
      case_id: "case-1047",
      actor_id: "u-1",
      action_type: "CASE_CREATED",
      summary: "Case FIR-2026-1047 created.",
      details_json: null,
      created_at: "2026-11-29T10:00:00Z",
    },
  ],
};

describe("Milestone 3 CaseDetailView Integration", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("restores persisted conversation memory, supports incident_date edit, and displays honest cross-case state", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/cases/case-1047") && method === "GET") {
        return Promise.resolve(jsonResponse(SAMPLE_DETAIL));
      }
      if (url.endsWith("/cases/case-1047/memory") && method === "GET") {
        return Promise.resolve(
          jsonResponse({
            case_id: "case-1047",
            crime_number: "FIR-2026-1047",
            evidence_folder_path: null,
            isolated_scope_key: "case:case-1047",
            activity_count: 1,
            message_count: 1,
            messages: [
              {
                id: "msg-1",
                case_id: "case-1047",
                user_id: "u-1",
                role: "user",
                content: "Restored prior conversation context for FIR-2026-1047.",
                language: "en",
                source_refs_json: null,
                created_at: "2026-12-01T10:00:00Z",
              },
            ],
          }),
        );
      }
      if (url.endsWith("/cases/case-1047/indicators") && method === "GET") {
        return Promise.resolve(jsonResponse([]));
      }
      if (url.endsWith("/cases/case-1047/cross-case-matches") && method === "GET") {
        return Promise.resolve(
          jsonResponse({
            case_id: "case-1047",
            crime_number: "FIR-2026-1047",
            parsed_evidence_available: false,
            coverage_note:
              "Automated CDR/IPDR/CAF/Bank record matching activates in Milestones 4–5.",
            matches: [],
          }),
        );
      }
      if (url.endsWith("/cases/case-1047") && method === "PATCH") {
        return Promise.resolve(
          jsonResponse({
            ...SAMPLE_DETAIL,
            incident_date: "2026-11-30",
          }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });

    render(
      <CaseDetailView
        token="tok-io"
        caseId="case-1047"
        onBackToCases={vi.fn()}
        onAssignFolder={vi.fn()}
      />,
    );

    expect(await screen.findByRole("heading", { name: "FIR-2026-1047" })).toBeInTheDocument();

    // Switch to Overview tab and verify restored conversation memory + honest cross-case state
    fireEvent.click(screen.getByRole("button", { name: "Overview" }));
    expect(
      await screen.findByText(
        "Restored prior conversation context for FIR-2026-1047.",
      ),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/No verified cross-case common-data matches found/i),
    ).toBeInTheDocument();

    // Open Edit Case modal and verify incident_date input is present & persisted
    fireEvent.click(screen.getByRole("button", { name: /Edit Case/i }));
    const dateInput = screen.getByLabelText("Incident Date");
    expect(dateInput).toHaveValue("2026-11-28");
    fireEvent.change(dateInput, { target: { value: "2026-11-30" } });
    fireEvent.click(screen.getByRole("button", { name: /Save Changes/i }));

    await waitFor(() => {
      const patchCall = fetchMock.mock.calls.find(
        ([u, opts]) =>
          String(u).endsWith("/cases/case-1047") && opts?.method === "PATCH",
      );
      expect(patchCall).toBeDefined();
      expect(String(patchCall?.[1]?.body)).toContain("2026-11-30");
    });
  });

  it("renders parsed cross-case matches with source files, raw references, and ambiguity warnings", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation((input, init) => {
      const url = String(input);
      const method = init?.method ?? "GET";

      if (url.endsWith("/cases/case-1047") && method === "GET") {
        return Promise.resolve(jsonResponse(SAMPLE_DETAIL));
      }
      if (url.endsWith("/cases/case-1047/memory") && method === "GET") {
        return Promise.resolve(
          jsonResponse({
            case_id: "case-1047",
            crime_number: "FIR-2026-1047",
            evidence_folder_path: null,
            isolated_scope_key: "case:case-1047",
            activity_count: 1,
            message_count: 0,
            messages: [],
          }),
        );
      }
      if (url.endsWith("/cases/case-1047/indicators") && method === "GET") {
        return Promise.resolve(jsonResponse([]));
      }
      if (url.endsWith("/cases/case-1047/cross-case-matches") && method === "GET") {
        return Promise.resolve(
          jsonResponse({
            case_id: "case-1047",
            crime_number: "FIR-2026-1047",
            parsed_evidence_available: true,
            coverage_note:
              "Evaluates parsed CDR, IPDR, CAF, and bank transaction records alongside registered case indicators.",
            matches: [
              {
                indicator_type: "phone",
                normalized_value: "9876543210",
                current_case_source_type: "cdr",
                current_case_source_reference: "caseA_cdr.csv:row:2",
                current_evidence_filename: "caseA_cdr.csv",
                matched_case_id: "case-2048",
                matched_crime_number: "FIR-2026-2048",
                matched_case_title: "Telegram Investment Scam",
                matched_source_type: "caf",
                matched_source_reference: "caseB_caf.csv:row:1",
                matched_evidence_filename: "caseB_caf.csv",
                current_case_sources: [
                  {
                    source_type: "cdr",
                    source_reference: "caseA_cdr.csv:row:2",
                    evidence_filename: "caseA_cdr.csv",
                  },
                  {
                    source_type: "caf",
                    source_reference: "caseA_caf_extra.csv:row:3",
                    evidence_filename: "caseA_caf_extra.csv",
                  },
                ],
                matched_case_sources: [
                  {
                    source_type: "caf",
                    source_reference: "caseB_caf.csv:row:1",
                    evidence_filename: "caseB_caf.csv",
                  },
                ],
                ambiguity_warning: null,
              },
              {
                indicator_type: "name",
                normalized_value: "arjun verma",
                current_case_source_type: "caf",
                current_case_source_reference: "caseA_caf.csv:row:2",
                current_evidence_filename: "caseA_caf.csv",
                matched_case_id: "case-2048",
                matched_crime_number: "FIR-2026-2048",
                matched_case_title: "Telegram Investment Scam",
                matched_source_type: "bank",
                matched_source_reference: "caseB_bank.xlsx:Stmt:row:8",
                matched_evidence_filename: "caseB_bank.xlsx",
                ambiguity_warning:
                  "Ambiguity warning: Name match alone is non-unique; corroborate with CAF or verified ID records.",
              },
            ],
          }),
        );
      }
      return Promise.resolve(jsonResponse({}, 404));
    });

    render(
      <CaseDetailView
        token="tok-io"
        caseId="case-1047"
        onBackToCases={vi.fn()}
        onAssignFolder={vi.fn()}
      />,
    );

    fireEvent.click(await screen.findByRole("button", { name: "Overview" }));
    expect(await screen.findByText("PARSED RECORDS INDEXED")).toBeInTheDocument();
    expect(screen.getByText(/PHONE: 9876543210/i)).toBeInTheDocument();
    expect(screen.getByText(/caseA_cdr.csv:row:2/i)).toBeInTheDocument();
    expect(screen.getByText(/caseA_caf_extra.csv:row:3/i)).toBeInTheDocument();
    expect(screen.getByText(/caseB_caf.csv:row:1/i)).toBeInTheDocument();
    expect(screen.getByText(/Ambiguity warning: Name match alone is non-unique/i)).toBeInTheDocument();
  });
});
