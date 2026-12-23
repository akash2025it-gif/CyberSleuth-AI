import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { IntelligenceWorkspaceView } from "../src/components/intelligence/IntelligenceWorkspaceView";
import type { CaseConversationMessageItem } from "../src/types/auth";

describe("Milestone 5 IntelligenceWorkspaceView", () => {
  it("renders intelligence overview, interactive relationship graph citations, bilingual chat, and guidance", async () => {
    const messages: CaseConversationMessageItem[] = [
      {
        id: "msg-1",
        case_id: "case-m5",
        user_id: "io-1",
        role: "user",
        content: "Initial case note",
        language: "en",
        source_refs_json: null,
        created_at: "2026-12-09T10:00:00Z",
      },
    ];

    const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = String(input);
      const method = (init?.method ?? "GET").toUpperCase();

      if (url.includes("/api/v1/cases?") || url.endsWith("/api/v1/cases")) {
        return new Response(
          JSON.stringify({
            items: [
              {
                id: "case-m5",
                crime_number: "FIR-2026-501",
                incident_date: "2026-12-01",
                police_station: "Central Cyber PS",
                district: "Chennai",
                title: "Telegram Fraud Probe",
                status: "in_progress",
                evidence_folder_path: "D:\\Evidence\\FIR-501",
                reopened_count: 0,
                updated_at: "2026-12-09T10:00:00Z",
              },
            ],
            total: 1,
            page: 1,
            page_size: 50,
            total_pages: 1,
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/overview")) {
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            analysis_scope_note: "Case scoped.",
            completeness: {
              cdr_count: 4,
              ipdr_count: 0,
              caf_count: 1,
              bank_count: 2,
              document_extract_count: 0,
              missing_sources: ["IPDR (IP Detail Records)"],
              warnings: [],
            },
            window_filter: { start_hour: 22, end_hour: 5, correlation_window_minutes: 30 },
            subject_profiles: [],
            top_contacts: [
              {
                phone_number: "9123456789",
                subscriber_name: null,
                identity_status: "unverified",
                total_calls: 4,
                incoming_calls: 1,
                outgoing_calls: 3,
                other_calls: 0,
                total_duration_seconds: 210,
                night_calls_count: 2,
                first_contact: "2026-12-01T22:10:00Z",
                last_contact: "2026-12-02T01:20:00Z",
                sample_citations: [
                  {
                    record_type: "cdr",
                    record_id: "r1",
                    filename: "cdr.csv",
                    raw_reference: "cdr.csv:row:3",
                    fact_classification: "direct_evidence",
                    excerpt: "9876543210 -> 9123456789",
                  },
                ],
              },
            ],
            hourly_activity: Array.from({ length: 24 }, (_, hour) => ({
              hour,
              call_count: hour === 22 ? 2 : 0,
              total_duration_seconds: hour === 22 ? 120 : 0,
            })),
            daily_activity: [],
            night_window_calls_count: 2,
            night_window_citations: [],
            repeated_identifiers: [
              {
                identifier_type: "imei",
                value: "356789012345678",
                occurrence_count: 3,
                associated_entities: ["9876543210", "9000099999"],
                ambiguity_warning: "Multi-SIM/shared device alert.",
                sample_citations: [
                  {
                    record_type: "cdr",
                    record_id: "r1",
                    filename: "cdr.csv",
                    raw_reference: "cdr.csv:row:3",
                    fact_classification: "direct_evidence",
                    excerpt: "Shared IMEI",
                  },
                ],
              },
            ],
            correlations: [
              {
                correlation_type: "call_before_transaction",
                classification: "analytical_indicator",
                title: "Transaction INR 25000.00 occurred 10 min after call",
                description: "Temporal proximity observed.",
                time_delta_seconds: 600,
                amount_inr: "25000.00",
                confidence_note: "Temporal indicator only.",
                citations: [
                  {
                    record_type: "cdr",
                    record_id: "r1",
                    filename: "cdr.csv",
                    raw_reference: "cdr.csv:row:3",
                    fact_classification: "analytical_indicator",
                    excerpt: "Call",
                  },
                ],
              },
            ],
            financial_summary: {
              transaction_count: 2,
              total_debits_inr: "25000.00",
              total_credits_inr: "50000.00",
              upi_transaction_count: 2,
            },
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/graph")) {
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            total_nodes: 2,
            total_edges: 1,
            nodes: [
              {
                id: "phone:9876543210",
                node_type: "phone",
                label: "9876543210",
                subtitle: "MSISDN",
                degree: 1,
                x: 220,
                y: 260,
                ambiguity_warning: null,
                source_records: [
                  {
                    record_type: "cdr",
                    record_id: "r1",
                    filename: "cdr.csv",
                    raw_reference: "cdr.csv:row:3",
                    fact_classification: "direct_evidence",
                    excerpt: "9876543210 -> 9123456789",
                  },
                ],
              },
              {
                id: "phone:9123456789",
                node_type: "phone",
                label: "9123456789",
                subtitle: "MSISDN",
                degree: 1,
                x: 680,
                y: 260,
                ambiguity_warning: null,
                source_records: [],
              },
            ],
            edges: [
              {
                id: "edge-0-called",
                source: "phone:9876543210",
                target: "phone:9123456789",
                edge_type: "CALLED",
                classification: "direct_evidence",
                weight: 4,
                label: "CDR Call (4)",
                confidence_note: "Direct telecom CDR record.",
                supporting_sources: [
                  {
                    record_type: "cdr",
                    record_id: "r1",
                    filename: "cdr.csv",
                    raw_reference: "cdr.csv:row:3",
                    fact_classification: "direct_evidence",
                    excerpt: "9876543210 -> 9123456789",
                  },
                ],
              },
            ],
            ambiguity_notices: [],
            missing_data_notice: null,
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/timeline")) {
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            active_source_filters: ["cdr", "ipdr", "bank"],
            sort_order: "asc",
            total_dated_events: 2,
            total_undated_events: 1,
            total_events: 3,
            missing_timestamp_notice:
              "1 evidence record(s) lack a valid parsed timestamp and are separated below with their original raw timestamp field preserved. Timestamps are never fabricated.",
            events: [
              {
                event_id: "cdr:r1",
                evidence_type: "cdr",
                case_id: "case-m5",
                crime_number: "FIR-2026-501",
                evidence_file_id: "ev-1",
                filename: "cdr.csv",
                raw_reference: "cdr.csv:row:3",
                sha256_prefix: "abcdef123456",
                event_timestamp: "2026-12-01T22:10:00Z",
                timestamp_raw: "2026-12-01 22:10:00",
                timestamp_status: "valid",
                title: "OUTGOING: 9876543210 -> 9123456789",
                summary: "Duration 95s | IMEI 356789012345678",
                details: {},
              },
              {
                event_id: "bank:b1",
                evidence_type: "bank",
                case_id: "case-m5",
                crime_number: "FIR-2026-501",
                evidence_file_id: "ev-2",
                filename: "bank.csv",
                raw_reference: "bank.csv:row:4",
                sha256_prefix: "112233445566",
                event_timestamp: "2026-12-01T22:20:00Z",
                timestamp_raw: "2026-12-01 22:20:00",
                timestamp_status: "valid",
                title: "Bank UPI: DR INR 25000.00 (SBIN0001234)",
                summary: "Counterparty: Mule Receiver",
                details: {},
              },
            ],
            undated_events: [
              {
                event_id: "ipdr:u1",
                evidence_type: "ipdr",
                case_id: "case-m5",
                crime_number: "FIR-2026-501",
                evidence_file_id: "ev-3",
                filename: "ipdr.csv",
                raw_reference: "ipdr.csv:row:9",
                sha256_prefix: "998877665544",
                event_timestamp: null,
                timestamp_raw: "INVALID_DATE",
                timestamp_status: "missing_or_unparsed",
                title: "IP Session (TCP): 10.0.0.5 -> 198.51.100.1",
                summary: "Public IP 203.0.113.45",
                details: {},
              },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/guidance")) {
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            executive_summary: "Case FIR-2026-501 holds 7 parsed evidence record(s).",
            disclaimer: "Analytical indicators are never proof of guilt.",
            key_findings: [],
            missing_information: ["IPDR (IP Detail Records)"],
            next_steps: ["Issue CAF requisition for 9123456789."],
            suggested_questions: [
              { language: "ta", question: "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?" },
            ],
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/model-status")) {
        return new Response(
          JSON.stringify({
            offline_only: true,
            local_ai_backend: "llama_cpp",
            active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
            model_file_present: false,
            runtime_installed: false,
            llm_available: false,
            model_sha256: null,
            status_message: "Local GGUF weights not found. Operating in deterministic evidence-retrieval mode.",
          }),
          { status: 200 },
        );
      }
      if (url.endsWith("/memory")) {
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            evidence_folder_path: "D:\\Evidence\\FIR-501",
            isolated_scope_key: "case:case-m5",
            activity_count: 1,
            message_count: messages.length,
            messages,
          }),
          { status: 200 },
        );
      }
      if (url.includes("/intelligence/chat") && method === "POST") {
        const body = init?.body ? JSON.parse(String(init.body)) : {};
        const question = String(body.question ?? "");
        if (question.toLowerCase().includes("bns")) {
          messages.push(
            {
              id: "msg-u-legal",
              case_id: "case-m5",
              user_id: "io-1",
              role: "user",
              content: question,
              language: "en",
              source_refs_json: null,
              created_at: "2026-12-09T10:03:00Z",
            },
            {
              id: "msg-a-legal",
              case_id: "case-m5",
              user_id: "io-1",
              role: "assistant",
              content: "Advisory legal reference for BNS Section 318.",
              language: "en",
              source_refs_json: [{ raw_reference: "bank.csv:row:4" }],
              created_at: "2026-12-09T10:03:01Z",
            },
          );
          return new Response(
            JSON.stringify({
              case_id: "case-m5",
              crime_number: "FIR-2026-501",
              user_message_id: "msg-u-legal",
              assistant_message_id: "msg-a-legal",
              detected_language: "en",
              answer: "Advisory legal reference for BNS Section 318.",
              evidence_facts: ["bank.csv:row:4: DR INR 25000.00"],
              analytical_indicators: [],
              hypotheses_and_gaps: [],
              citations: [],
              unsupported_or_insufficient: false,
              prompt_injection_blocked: false,
              model_status: {
                offline_only: true,
                local_ai_backend: "llama_cpp",
                active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
                model_file_present: false,
                runtime_installed: false,
                llm_available: false,
                model_sha256: null,
                status_message: "Deterministic mode.",
              },
              model_metadata: { llm_used: false },
              legal_assistance: {
                case_id: "case-m5",
                crime_number: "FIR-2026-501",
                detected_language: "en",
                legal_source_available: true,
                refusal_or_verification_required: false,
                unverified_or_missing_sections: [],
                mandatory_disclaimer:
                  "Advisory only — non-binding statutory reference. Verify with official Gazette texts.",
                legal_provisions: [
                  {
                    statute_code: "BNS",
                    statute_title: "Bharatiya Nyaya Sanhita, 2023",
                    act_number: "Act No. 45 of 2023",
                    section_number: "318",
                    section_title: "Cheating",
                    section_reference: "Section 318, Bharatiya Nyaya Sanhita, 2023",
                    issuing_authority: "Parliament of India",
                    publication_version_date: "2023-12-25",
                    effective_date: "2024-07-01",
                    source_title: "Bharatiya Nyaya Sanhita, 2023 (India Code)",
                    verified_provision_text:
                      "Whoever, by deceiving any person, fraudulently or dishonestly induces...",
                    legacy_equivalents: ["IPC Section 415", "IPC Section 420"],
                    transition_explanation:
                      "Replaces IPC Section 415/420 for offences committed on or after 2024-07-01.",
                  },
                ],
                evidence_identified: ["bank.csv:row:4: DR INR 25000.00"],
                possible_relevance: ["May relate to dishonest inducement / financial transfer."],
                missing_information: ["Complainant statement on deception not yet uploaded."],
                ai_commentary: null,
                citations: [],
                answer: "Advisory legal reference for BNS Section 318.",
                prompt_injection_blocked: false,
                model_status: {
                  offline_only: true,
                  local_ai_backend: "llama_cpp",
                  active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
                  model_file_present: false,
                  runtime_installed: false,
                  llm_available: false,
                  model_sha256: null,
                  status_message: "Deterministic mode.",
                },
                model_metadata: { llm_used: false },
              },
            }),
            { status: 200 },
          );
        }

        messages.push(
          {
            id: "msg-u",
            case_id: "case-m5",
            user_id: "io-1",
            role: "user",
            content: "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?",
            language: "ta",
            source_refs_json: null,
            created_at: "2026-12-09T10:02:00Z",
          },
          {
            id: "msg-a",
            case_id: "case-m5",
            user_id: "io-1",
            role: "assistant",
            content: "நேரடி சான்று உண்மைகள்: 9123456789 (4 calls)",
            language: "ta",
            source_refs_json: [{ raw_reference: "cdr.csv:row:3" }],
            created_at: "2026-12-09T10:02:01Z",
          },
        );
        return new Response(
          JSON.stringify({
            case_id: "case-m5",
            crime_number: "FIR-2026-501",
            user_message_id: "msg-u",
            assistant_message_id: "msg-a",
            detected_language: "ta",
            answer: "நேரடி சான்று உண்மைகள்: 9123456789 (4 calls)",
            evidence_facts: ["9123456789 (4 calls)"],
            analytical_indicators: [],
            hypotheses_and_gaps: [],
            citations: [
              {
                record_type: "cdr",
                record_id: "r1",
                filename: "cdr.csv",
                raw_reference: "cdr.csv:row:3",
                fact_classification: "direct_evidence",
                excerpt: "9876543210 -> 9123456789",
              },
            ],
            unsupported_or_insufficient: false,
            prompt_injection_blocked: false,
            model_status: {
              offline_only: true,
              local_ai_backend: "llama_cpp",
              active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
              model_file_present: false,
              runtime_installed: false,
              llm_available: false,
              model_sha256: null,
              status_message: "Deterministic mode.",
            },
            model_metadata: { llm_used: false },
          }),
          { status: 200 },
        );
      }

      return new Response(JSON.stringify({ detail: `Unhandled mock ${url}` }), { status: 404 });
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <IntelligenceWorkspaceView
        token="tok-io"
        initialCaseId="case-m5"
        onOpenCases={vi.fn()}
      />,
    );

    expect(await screen.findByText("9123456789")).toBeInTheDocument();
    expect(screen.getByText(/Multi-SIM\/shared device alert/i)).toBeInTheDocument();
    expect(screen.getByText(/Results are generated using available case records/i)).toBeInTheDocument();

    // Switch to Evidence Timeline tab (FR-8) & verify dated + undated traceability
    fireEvent.click(screen.getByRole("button", { name: /Evidence Timeline/i }));
    expect(
      await screen.findByText(/OUTGOING: 9876543210 -> 9123456789/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Bank UPI: DR INR 25000.00/i)).toBeInTheDocument();
    expect(screen.getByText(/Source: bank.csv:row:4/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Undated \/ Unparsed Timestamp Records \(1\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Source: ipdr.csv:row:9/i)).toBeInTheDocument();

    // Switch to Relationship Graph & click a node
    fireEvent.click(screen.getByRole("button", { name: /Relationship Graph/i }));
    expect(await screen.findByText("9876543210")).toBeInTheDocument();
    fireEvent.click(screen.getByText("9876543210"));
    await waitFor(() => {
      expect(screen.getByText("cdr.csv:row:3")).toBeInTheDocument();
    });

    // Switch to Investigation Chat & test Tamil query
    fireEvent.click(screen.getByRole("button", { name: /Investigation Chat/i }));
    const input = await screen.findByLabelText("Ask investigation question");
    fireEvent.change(input, {
      target: { value: "இந்த வழக்கில் அதிகமாக call செய்த நம்பர்கள் யாவை?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ask Assistant/i }));
    expect(
      await screen.findByText(/நேரடி சான்று உண்மைகள்: 9123456789/i),
    ).toBeInTheDocument();
    expect(screen.queryByTestId("legal-assistance-panel")).not.toBeInTheDocument();

    // Test explicit legal query renders Advisory Legal Reference panel
    fireEvent.change(input, {
      target: { value: "Which BNS section applies to this cheating case?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Ask Assistant/i }));
    const legalPanel = await screen.findByTestId("legal-assistance-panel");
    expect(legalPanel).toHaveTextContent(/Advisory only — non-binding statutory reference/i);
    expect(legalPanel).toHaveTextContent(/Section 318, Bharatiya Nyaya Sanhita, 2023/i);
    expect(legalPanel).toHaveTextContent(/IPC Section 415; IPC Section 420/i);

    // Switch to Summary & Guidance tab
    fireEvent.click(screen.getByRole("button", { name: /Summary & Guidance/i }));
    expect(
      await screen.findByText(/Analytical indicators are never proof of guilt/i),
    ).toBeInTheDocument();
  });
});
