import { screen } from "@testing-library/react";
import DashboardPage from "@/features/DashboardPage";
import { renderWithProviders } from "./testUtils";

describe("DashboardPage", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("renders dashboard headings and API-backed sections", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      let body: unknown = [];
      if (url.includes("/ops/stats/")) body = { open_incidents: 4, active_runs: 2 };
      if (url.includes("/health/")) body = { database: { ok: true, detail: "connected" } };
      if (url.includes("/agents/runs/")) body = [{ id: "r1", request: "Investigate billing latency", workflow: "investigation", status: "completed", created_at: "2026-01-02T00:00:00Z" }];
      if (url.includes("/ops/incidents/")) body = { results: [{ key: "INC-1", title: "Billing latency", severity: 2 }] };
      if (url.includes("/models/usage/")) body = { by_model: [{ model_used: "gemini", calls: 12 }] };
      return new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithProviders(<DashboardPage />);

    expect(await screen.findByText("Dashboard")).toBeInTheDocument();
    expect(await screen.findByText("open incidents")).toBeInTheDocument();
    expect(await screen.findByText("4")).toBeInTheDocument();
    expect(await screen.findByText("Investigate billing latency")).toBeInTheDocument();
  });
});
