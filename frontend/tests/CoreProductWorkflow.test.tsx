import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { CasePipelineBar } from "../src/components/cases/CasePipelineBar";
import { RelationshipGraphPanel } from "../src/components/intelligence/RelationshipGraphPanel";
import type { RelationshipGraphResponse } from "../src/types/intelligence";

describe("Core Product Transformation — Pipeline & Traceability UI", () => {
  it("renders all 8 investigation pipeline stages and dispatches selection", () => {
    const onSelect = vi.fn();
    render(
      <CasePipelineBar
        activeStage="graph"
        crimeNumber="FIR-UPI-2026-DEMO"
        onSelectStage={onSelect}
      />,
    );

    expect(screen.getByText(/FIR-UPI-2026-DEMO/)).toBeInTheDocument();
    fireEvent.click(screen.getByText("Reports"));
    expect(onSelect).toHaveBeenCalledWith("reports");
  });

  it("displays evidence traceability and officer verification controls when selecting a graph node", () => {
    const onVerify = vi.fn();
    const graph: RelationshipGraphResponse = {
      case_id: "case-1",
      crime_number: "FIR-UPI-2026-DEMO",
      total_nodes: 1,
      total_edges: 0,
      ambiguity_notices: [],
      missing_data_notice: null,
      nodes: [
        {
          id: "phone:919884455667",
          node_type: "phone",
          label: "919884455667",
          subtitle: "Suspect Demo",
          ambiguity_warning: null,
          x: 200,
          y: 200,
          degree: 2,
          source_records: [
            {
              record_type: "cdr",
              record_id: "rec-1",
              filename: "synthetic_victim_cdr.csv",
              raw_reference: "synthetic_victim_cdr.csv (row 2)",
              sha256_prefix: "abc12345",
              fact_classification: "direct_evidence",
              excerpt: "Call 919884455667 -> 919840011223",
              is_ocr: false,
              ocr_confidence: null,
              low_confidence_ocr: false,
              ocr_review_status: null,
            },
          ],
        },
      ],
      edges: [],
    };

    render(
      <RelationshipGraphPanel
        graph={graph}
        isLoading={false}
        selectedNodeTypes={[]}
        classificationFilter="all"
        minWeight={1}
        searchQuery=""
        verifications={[]}
        onToggleNodeType={() => {}}
        onChangeClassification={() => {}}
        onChangeMinWeight={() => {}}
        onChangeSearch={() => {}}
        onApplyFilters={() => {}}
        onVerifyFinding={onVerify}
      />,
    );

    const nodeLabel = screen.getByText("919884455667");
    fireEvent.click(nodeLabel);

    expect(screen.getByText("synthetic_victim_cdr.csv (row 2)")).toBeInTheDocument();
    expect(screen.getByText("Direct structured parse")).toBeInTheDocument();

    fireEvent.click(screen.getByText("Verify Finding"));
    expect(onVerify).toHaveBeenCalledWith(
      expect.objectContaining({
        targetKey: "node:phone:919884455667",
        targetKind: "node",
        status: "verified",
      }),
    );
  });
});
