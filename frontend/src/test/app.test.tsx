import { screen } from "@testing-library/react";
import App from "@/App";
import { auth } from "@/lib/api";
import { renderWithProviders } from "./testUtils";

describe("application routing", () => {
  beforeEach(() => {
    auth.set("test-token", "test-refresh");
    vi.restoreAllMocks();
  });

  afterEach(() => auth.clear());

  it("redirects unauthenticated users to login", () => {
    auth.clear();
    renderWithProviders(<App />, { route: "/benchmarks" });
    expect(screen.getByText("Welcome back")).toBeInTheDocument();
  });

  it.each([
    "/", "/investigate", "/runs", "/runs/run-1", "/incidents", "/incidents/INC-1",
    "/tickets", "/approvals", "/documents", "/documents/1", "/search", "/graph",
    "/memory", "/judgments", "/policies", "/traces", "/traces/trace-1",
    "/benchmarks", "/data", "/settings", "/how-it-works",
  ])("renders protected route %s without crashing", (route) => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    expect(() => renderWithProviders(<App />, { route })).not.toThrow();
  });

  it("redirects unknown routes to the dashboard", () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify([]), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
    renderWithProviders(<App />, { route: "/missing-route" });
    expect(screen.getByText("OpsMind")).toBeInTheDocument();
  });
});
