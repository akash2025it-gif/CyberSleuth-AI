import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../src/App";

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("CyberSleuth AI Milestone 2 Authentication & Dashboards", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders initial administrator setup when zero users exist", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonResponse({
        requires_initial_setup: true,
        database_status: "connected",
        offline_mode: true,
      }),
    );

    render(<App />);
    expect(
      await screen.findByText("Create Initial Administrator"),
    ).toBeInTheDocument();
  });

  it("displays invalid login error banner from backend", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          requires_initial_setup: false,
          database_status: "connected",
          offline_mode: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({ detail: "Invalid username or password." }, 401),
      );

    render(<App />);
    const userInput = await screen.findByLabelText("Operator Username");
    const passInput = screen.getByLabelText("Password");

    fireEvent.change(userInput, { target: { value: "io_test" } });
    fireEvent.change(passInput, { target: { value: "wrongpass" } });
    fireEvent.click(
      screen.getByRole("button", { name: /Authenticate & Enter Workstation/i }),
    );

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Invalid username or password.",
    );
  });

  it("logs in Investigating Officer and renders honest empty Command Centre", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          requires_initial_setup: false,
          database_status: "connected",
          offline_mode: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "tok-io-123",
          token_type: "bearer",
          user: {
            id: "u-1",
            username: "io_meena",
            full_name: "Meena Sundaram",
            badge_number: "TN-CYB-204",
            rank_title: "Inspector",
            role: "investigating_officer",
            permissions: ["case:manage"],
            is_active: true,
            last_login_at: null,
            created_at: "2026-12-07T10:00:00Z",
          },
          session: {
            session_id: "s-1",
            is_locked: false,
            inactivity_timeout_minutes: 30,
            last_activity_at: "2026-12-07T10:00:00Z",
            expires_at: "2026-12-07T22:00:00Z",
          },
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          active_investigations_count: 0,
          total_cases_count: 0,
          pending_evidence_reviews_count: 0,
          processing_warnings_count: 0,
          recent_reports_count: 0,
          recent_cases: [],
          pending_evidence_items: [],
          recent_activities: [],
          system_readiness: {
            offline_mode: true,
            database_status: "connected",
            model_status: "not_installed",
            active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
            inactivity_timeout_minutes: 30,
          },
        }),
      );

    render(<App />);
    fireEvent.change(await screen.findByLabelText("Operator Username"), {
      target: { value: "io_meena" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "OfficerPass#2026" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Authenticate & Enter Workstation/i }),
    );

    expect(
      await screen.findByText(/Welcome, Inspector Meena Sundaram/i),
    ).toBeInTheDocument();
    expect(
      screen.getByText("No Active Investigations Assigned"),
    ).toBeInTheDocument();
  });

  it("logs in Administrator and renders Admin Dashboard without IO modules", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch");
    fetchMock
      .mockResolvedValueOnce(
        jsonResponse({
          requires_initial_setup: false,
          database_status: "connected",
          offline_mode: true,
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          access_token: "tok-adm-123",
          token_type: "bearer",
          user: {
            id: "u-admin",
            username: "sys_admin",
            full_name: "Arvind Kumar",
            badge_number: "ADM-01",
            rank_title: "System Administrator",
            role: "administrator",
            permissions: ["admin:users", "admin:health"],
            is_active: true,
            last_login_at: null,
            created_at: "2026-12-07T10:00:00Z",
          },
          session: {
            session_id: "s-2",
            is_locked: false,
            inactivity_timeout_minutes: 30,
            last_activity_at: "2026-12-07T10:00:00Z",
            expires_at: "2026-12-07T22:00:00Z",
          },
        }),
      )
      .mockResolvedValueOnce(
        jsonResponse({
          total_users_count: 2,
          active_officers_count: 1,
          active_admins_count: 1,
          inactive_users_count: 0,
          audit_events_count: 3,
          system_settings_count: 0,
          recent_audit_logs: [],
          system_readiness: {
            offline_mode: true,
            database_status: "connected",
            model_status: "not_installed",
            active_model_filename: "qwen2.5-7b-instruct-q4_k_m.gguf",
            inactivity_timeout_minutes: 30,
          },
        }),
      );

    render(<App />);
    fireEvent.change(await screen.findByLabelText("Operator Username"), {
      target: { value: "sys_admin" },
    });
    fireEvent.change(screen.getByLabelText("Password"), {
      target: { value: "AdminPass#2026" },
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Authenticate & Enter Workstation/i }),
    );

    expect(
      await screen.findByText(/System Governance & Security Overview/i),
    ).toBeInTheDocument();
    await waitFor(() => {
      expect(screen.queryByText("AI Assistant")).not.toBeInTheDocument();
    });
  });
});
