import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import {
  extractRecordNumber,
  formatDuration,
  formatUtcDateAndTime,
  parseCopilotReportSections,
  parseStructuredEvidenceRecord,
} from "../src/lib/forensicEvidenceFormatter";
import { CopilotReportMessage } from "../src/components/intelligence/CopilotReportMessage";
import type { SourceCitationItem } from "../src/types/intelligence";

describe("Forensic Evidence Formatter & Copilot Report UI", () => {
  it("formats CDR records with exact UTC preservation, duration, and raw_reference intact", () => {
    const cit: SourceCitationItem = {
      record_type: "cdr",
      record_id: "rec-1",
      filename: "cdr_evidence.csv",
      raw_reference: "uploads/abc_cdr_evidence.csv:row:2",
      sha256_prefix: "9167f2d590af",
      fact_classification: "direct_evidence",
      excerpt: "9884455667 -> 9840011223 at 2026-12-01 22:41:10 UTC (245s, INCOMING) @ CHN-TWR-114",
    };

    const card = parseStructuredEvidenceRecord(cit, 1);
    expect(card.heading).toBe("CALL RECORD 1");
    expect(card.recordNumber).toBe("2");
    expect(card.citation.raw_reference).toBe("uploads/abc_cdr_evidence.csv:row:2");
    expect(card.fields).toEqual([
      { label: "Calling Number", value: "9884455667" },
      { label: "Receiving Number", value: "9840011223" },
      { label: "Date", value: "01 December 2026" },
      { label: "Time", value: "10:41 PM (UTC)" },
      { label: "Duration", value: "4 minutes 5 seconds" },
      { label: "Call Type", value: "Incoming (as recorded in source)" },
      { label: "Cell Tower ID", value: "CHN-TWR-114" },
    ]);
  });

  it("handles IPDR, CAF, Bank, and missing/malformed fields honestly without fabricating values", () => {
    const ipdr: SourceCitationItem = {
      record_type: "ipdr",
      record_id: "rec-2",
      filename: "very_long_isp_session_export_2026_12_01_chennai_division.csv",
      raw_reference: "uploads/xyz_ipdr.csv:row:7",
      fact_classification: "direct_evidence",
      excerpt: "Src ?:? -> Dst 172.67.188.45:? | Public IP — | unknown time | 1024 B",
    };
    const ipdrCard = parseStructuredEvidenceRecord(ipdr, 1);
    expect(ipdrCard.heading).toBe("IP SESSION 1");
    expect(ipdrCard.fields.find((f) => f.label === "Source IP")?.value).toBe(
      "Not available in source data",
    );
    expect(ipdrCard.fields.find((f) => f.label === "Destination IP")?.value).toBe("172.67.188.45");
    expect(ipdrCard.fields.find((f) => f.label === "Session Date")?.value).toBe(
      "Not available in source data",
    );

    const caf: SourceCitationItem = {
      record_type: "caf",
      record_id: "rec-3",
      filename: "caf.csv",
      raw_reference: "uploads/caf.csv:row:4",
      fact_classification: "direct_evidence",
      excerpt: "MSISDN 9840011223 | Subscriber: Test Subscriber | IMEI: 358910094512340 | Operator: Airtel",
    };
    const cafCard = parseStructuredEvidenceRecord(caf, 1);
    expect(cafCard.heading).toBe("SUBSCRIBER RECORD 1");
    expect(cafCard.fields[1].value).toBe("Test Subscriber");

    const bank: SourceCitationItem = {
      record_type: "bank",
      record_id: "rec-4",
      filename: "bank.csv",
      raw_reference: "uploads/bank.csv:row:3",
      fact_classification: "direct_evidence",
      excerpt: "Acct XXXX4821 | 2026-12-01 22:47:00 UTC | DR 48500.00 | UPI/P2M/Mule",
    };
    const bankCard = parseStructuredEvidenceRecord(bank, 1);
    expect(bankCard.heading).toBe("BANK TRANSACTION 1");
    expect(bankCard.fields.find((f) => f.label === "Transaction Type")?.value).toBe(
      "Debit (Outgoing)",
    );
    expect(bankCard.fields.find((f) => f.label === "Amount")?.value).toBe("INR 48500.00");

    expect(formatDuration(0)).toBe("0 seconds");
    expect(formatDuration("bad")).toBe("Not available in source data");
    expect(formatUtcDateAndTime("2026-12-01 00:05:00 UTC")).toEqual({
      date: "01 December 2026",
      time: "12:05 AM (UTC)",
    });
    expect(extractRecordNumber("uploads/doc.pdf:page:5")).toBe("Page 5");
  });

  it("organizes Copilot report into 5 sections and triggers View Original Evidence with exact citation", () => {
    const content = [
      "Case summary narrative from approved tools.",
      "Direct Evidence Facts:",
      "• [generate_case_summary] Case holds 11 parsed records.",
      "Analytical Indicators (Not Proof of Guilt):",
      "• Rapid credit followed by debit observed.",
      "Missing Information / Caveats:",
      "• Missing evidence categories in case: Document / OCR Extracts.",
    ].join("\n");

    const parsed = parseCopilotReportSections(content);
    expect(parsed.hasStructuredSections).toBe(true);
    expect(parsed.limitationLines[0]).toContain(
      "Document / OCR Extracts are not currently available in this investigation.",
    );

    const onInspect = vi.fn();
    const refs = [
      {
        record_type: "cdr",
        record_id: "r1",
        filename: "synthetic_victim_cdr.csv",
        raw_reference: "uploads/123_synthetic_victim_cdr.csv:row:2",
        sha256_prefix: "9167f2d590af",
        fact_classification: "direct_evidence",
        excerpt: "9884455667 -> 9840011223 at 2026-12-01 22:41:10 UTC (245s, INCOMING) @ CHN-TWR-114",
      },
    ];

    render(
      React.createElement(CopilotReportMessage, {
        content,
        sourceRefs: refs,
        onInspectCitation: onInspect,
      }),
    );

    expect(screen.getByText("1. Investigation Summary")).toBeInTheDocument();
    expect(screen.getByText("2. Key Evidence Findings")).toBeInTheDocument();
    expect(screen.getByText("3. Individual Evidence Records (1)")).toBeInTheDocument();
    expect(screen.getByText("4. Missing Information / Limitations")).toBeInTheDocument();
    expect(screen.getByText("5. Evidence Sources")).toBeInTheDocument();
    expect(screen.getByText("CALL RECORD 1")).toBeInTheDocument();

    const inspectButtons = screen.getAllByRole("button", { name: /View Original Evidence/i });
    fireEvent.click(inspectButtons[0]);
    expect(onInspect).toHaveBeenCalledTimes(1);
    expect(onInspect.mock.calls[0][0].raw_reference).toBe(
      "uploads/123_synthetic_victim_cdr.csv:row:2",
    );
  });
});
