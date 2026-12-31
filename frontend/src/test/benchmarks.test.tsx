import userEvent from "@testing-library/user-event";
import { fireEvent, screen } from "@testing-library/react";

import BenchmarksPage from "@/features/BenchmarksPage";
import { renderWithProviders } from "./testUtils";

describe("BenchmarksPage", () => {
  beforeEach(() => vi.restoreAllMocks());

  it("rejects invalid suite JSON", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([
        { key: "agents", description: "Agent benchmark", defaults: { limit: 3 } },
      ]), { status: 200, headers: { "Content-Type": "application/json" } }),
    );

    renderWithProviders(<BenchmarksPage />);
    const suiteTextareas = await screen.findAllByRole("textbox");
    await user.clear(suiteTextareas[0]);
    fireEvent.change(suiteTextareas[0], { target: { value: "{" } });
    await user.click(screen.getByRole("button", { name: "Run" }));

    expect(await screen.findByText("Invalid JSON for agents")).toBeInTheDocument();
  });

  it("starts a suite and selects the created run", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/evaluation/suites/")) {
        return new Response(JSON.stringify([
          { key: "agents", description: "Agent benchmark", defaults: { limit: 3 } },
        ]), { status: 200, headers: { "Content-Type": "application/json" } });
      }
      if (url.includes("/evaluation/runs/") && init?.method === "POST") {
        return new Response(JSON.stringify({ id: "run-1", suite: "agents", status: "running", progress: 0.2, created_at: "2026-01-02T00:00:00Z", results: {} }), {
          status: 201,
          headers: { "Content-Type": "application/json" },
        });
      }
      return new Response(JSON.stringify([
        { id: "run-1", suite: "agents", status: "running", progress: 0.2, created_at: "2026-01-02T00:00:00Z", results: {} },
      ]), { status: 200, headers: { "Content-Type": "application/json" } });
    });

    renderWithProviders(<BenchmarksPage />);
    await screen.findAllByText("agents");
    await user.click(screen.getByRole("button", { name: "Run" }));

    expect((await screen.findAllByText("running")).length).toBeGreaterThan(0);
  });
});
