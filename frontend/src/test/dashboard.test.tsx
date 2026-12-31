import { screen } from "@testing-library/react";
import DashboardPage from "@/features/DashboardPage";
import { renderWithProviders } from "./testUtils";

describe("DashboardPage", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("shows operational metrics, actionable attention items, activity, and quick actions from APIs", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      let body: unknown = [];
      if (url.includes("/ops/stats/")) {
        body = {
          open_incidents: 4,
          critical_incidents: 1,
          pending_approvals: 1,
          active_investigations: 2,
          failed_investigations: 1,
        };
      }
      if (url.includes("/ops/incidents/")) {
        body = { results: [{ key: "INC-1", title: "Billing latency", status: "open", severity: 2, opened_at: "2026-01-02T00:00:00Z" }] };
      }
      if (url.includes("/agents/runs/")) {
        body = [{ id: "r1", request: "Investigate checkout failures", workflow: "investigation", status: "failed", created_at: "2026-01-03T00:00:00Z" }];
      }
      if (url.includes("/workflows/approvals/")) {
        body = [{ id: "a1", run_id: "r2", action: { type: "Database remediation" }, reason: "Risky action", requested_at: "2026-01-04T00:00:00Z" }];
      }
      if (url.includes("/knowledge/documents/")) {
        body = [{ id: "doc1", title: "Billing runbook", created_at: "2026-01-05T00:00:00Z", current_version: { status: "failed" } }];
      }
      if (url.includes("/ops/services/")) body = [{ key: "billing-api", open_incidents: 1 }];
      if (url.includes("/workflows/audit/")) {
        body = [{ id: "event1", event: "action.executed", created_at: "2026-01-06T00:00:00Z", details: { action: "Restart service" } }];
      }
      return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByRole("heading", { name: "Operations overview" })).toBeInTheDocument();
    expect(await screen.findByText("Critical · SEV2")).toBeInTheDocument();
    expect(screen.getByText("Investigate checkout failures")).toBeInTheDocument();
    expect(screen.getByText("Database remediation")).toBeInTheDocument();
    expect(screen.getByText("Billing runbook")).toBeInTheDocument();
    expect(screen.getByText("Alert feed not configured")).toBeInTheDocument();
    expect(screen.getByText("Incident-based status · not live telemetry")).toBeInTheDocument();
    expect(screen.getByText("Action executed")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /New investigation/ })).toHaveAttribute("href", "/investigate");
    expect(screen.getByRole("link", { name: /Explore knowledge graph/ })).toHaveAttribute("href", "/graph");
    expect(screen.getByLabelText("Operational summary")).toHaveTextContent("Open incidents4");
    expect(screen.getByLabelText("Operational summary")).toHaveTextContent("Failed investigations1");
  });
});
