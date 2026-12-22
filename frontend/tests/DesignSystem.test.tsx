import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import App from "../src/App";
import { DataTable, EmptyState, Input } from "../src/components/ui";
import { PALETTE } from "../src/design-system/tokens";

describe("CyberSleuth AI Design System (Milestone 1)", () => {
  it("enforces the exact approved palette tokens", () => {
    expect(PALETTE.midnightNavy).toBe("#060D1A");
    expect(PALETTE.elevatedNavy).toBe("#0B1528");
    expect(PALETTE.surfaceNavy).toBe("#111F38");
    expect(PALETTE.forensicBlue).toBe("#2563EB");
    expect(PALETTE.cyanHighlight).toBe("#22D3EE");
    expect(PALETTE.restrainedAmber).toBe("#F59E0B");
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

  it("renders CyberSleuth AI login screen honestly when backend is unreachable", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(
      new Error("offline test"),
    );

    render(<App />);

    expect(
      await screen.findByText("Local Backend Service Unreachable"),
    ).toBeInTheDocument();
    expect(screen.getAllByText(/CyberSleuth/i).length).toBeGreaterThan(0);
  });
});
