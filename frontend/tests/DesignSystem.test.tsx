import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { DataTable, EmptyState, Input } from "../src/components/ui";
import { PALETTE } from "../src/design-system/tokens";

describe("CyberSleuth AI Design System (Milestone 1)", () => {
  it("enforces the exact approved palette tokens", () => {
    expect(PALETTE.obsidian).toBe("#171717");
    expect(PALETTE.graphite).toBe("#292929");
    expect(PALETTE.warmIvory).toBe("#F5F1E8");
    expect(PALETTE.champagne).toBe("#B99A65");
    expect(PALETTE.stone).toBe("#A7A196");
    expect(PALETTE.mutedCrimson).toBe("#8D3939");
  });

  it("renders accessible input error alerts and honest empty table state", () => {
    render(
      <div>
        <Input label="Crime Number" errorText="Crime number is required" />
        <DataTable
          caption="Empty evidence list"
          columns={[{ key: "id", header: "ID", render: (r: { id: string }) => r.id }]}
          rows={[]}
          getRowKey={(r) => r.id}
          emptyState={
            <EmptyState
              title="No Evidence Files"
              description="Assign a case folder manually to scan files."
            />
          }
        />
      </div>,
    );

    expect(screen.getByLabelText("Crime Number")).toHaveAttribute(
      "aria-invalid",
      "true",
    );
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Crime number is required",
    );
    expect(screen.getByText("No Evidence Files")).toBeInTheDocument();
  });

  it("renders CyberSleuth AI workstation foundation without fake case metrics", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValueOnce(
      new Error("offline test"),
    );

    render(<App />);

    expect(screen.getByText("CyberSleuth")).toBeInTheDocument();
    expect(
      screen.getByText("No Active Investigation Cases Loaded"),
    ).toBeInTheDocument();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Integrity Alert Preview",
    );
  });
});
