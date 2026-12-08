import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CaseManagementView } from "../src/components/cases/CaseManagementView";
import { AssignEvidenceFolderView } from "../src/components/cases/AssignEvidenceFolderView";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("Milestone 3 Case Management & Folder Assignment UI", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Case Management table, search, and New Case modal", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonResponse({
        items: [
          {
            id: "c-1047",
            crime_number: "FIR-2026-1047",
            incident_date: "2026-11-28",
            police_station: "Central Cyber PS",
            district: "Chennai",
            title: "Cyber Fraud",
            description: "UPI probe",
            status: "in_progress",
            evidence_folder_path: null,
            reopened_count: 0,
            created_at: "2026-12-01T10:00:00Z",
            updated_at: "2026-12-07T10:00:00Z",
          },
        ],
        total: 1,
        page: 1,
        page_size: 8,
        total_pages: 1,
      }),
    );

    const onSelectCase = vi.fn();
    const onAssignFolder = vi.fn();

    render(
      <CaseManagementView
        token="tok-1"
        onSelectCase={onSelectCase}
        onAssignFolder={onAssignFolder}
      />,
    );

    expect(await screen.findByText("FIR-2026-1047")).toBeInTheDocument();
    expect(screen.getByText("Central Cyber PS")).toBeInTheDocument();

    fireEvent.click(screen.getByText("FIR-2026-1047"));
    expect(onSelectCase).toHaveBeenCalledWith("c-1047");

    fireEvent.click(screen.getByRole("button", { name: /New Case/i }));
    expect(
      screen.getByText("Register New Investigation Case"),
    ).toBeInTheDocument();
  });

  it("validates and assigns manually selected local evidence folder", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          is_valid: true,
          normalized_path: "D:\\Evidence\\FIR-2026-1047",
          file_count: 3,
          reason: null,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          id: "c-1047",
          crime_number: "FIR-2026-1047",
          incident_date: "2026-11-28",
          police_station: "Central Cyber PS",
          district: "Chennai",
          title: "Cyber Fraud",
          description: "UPI probe",
          status: "in_progress",
          assigned_officer_id: "u-1",
          evidence_folder_path: "D:\\Evidence\\FIR-2026-1047",
          reopened_count: 0,
          closed_at: null,
          created_at: "2026-12-01T10:00:00Z",
          updated_at: "2026-12-07T10:00:00Z",
          activities: [],
        }),
      );

    const onAssigned = vi.fn();
    render(
      <AssignEvidenceFolderView
        token="tok-1"
        caseId="c-1047"
        crimeNumber="FIR-2026-1047"
        existingFolderPath={null}
        onAssigned={onAssigned}
        onCancel={vi.fn()}
      />,
    );

    const pathInput = screen.getByLabelText("Local Directory Path");
    fireEvent.change(pathInput, {
      target: { value: "D:\\Evidence\\FIR-2026-1047" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Validate Path/i }));

    expect(
      await screen.findByText(/Valid folder \(3 top-level files detected\)/i),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Assign Folder/i }));
    await waitFor(() => {
      expect(onAssigned).toHaveBeenCalledTimes(1);
    });
  });
});
