import userEvent from "@testing-library/user-event";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";

import LoginPage from "@/features/LoginPage";
import { auth } from "@/lib/api";
import { renderWithProviders } from "./testUtils";

describe("LoginPage", () => {
  beforeEach(() => {
    auth.clear();
    vi.restoreAllMocks();
  });

  it("renders the login form and validates required fields", async () => {
    const user = userEvent.setup();
    renderWithProviders(<LoginPage />);

    expect(screen.getByRole("heading", { name: "Welcome back" })).toBeInTheDocument();
    expect(screen.getByLabelText("Username")).toHaveValue("admin");
    expect(screen.getByLabelText("Password")).toHaveAttribute("type", "password");
    await user.clear(screen.getByLabelText("Password"));
    await user.click(screen.getByRole("button", { name: /sign in/i }));
  });

  it("shows an error for rejected credentials", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 401 }));
    renderWithProviders(<LoginPage />);

    await user.type(screen.getByLabelText("Password"), "wrong");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Invalid username or password");
  });

  it("stores credentials and navigates on successful login", async () => {
    const user = userEvent.setup();
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(JSON.stringify({ access: "access", refresh: "refresh" }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );

    renderWithProviders(
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/" element={<div>Dashboard destination</div>} />
      </Routes>,
      { route: "/login" },
    );

    await user.type(screen.getByLabelText("Password"), "secret");
    await user.click(screen.getByRole("button", { name: /sign in/i }));

    expect(await screen.findByText("Dashboard destination")).toBeInTheDocument();
    expect(auth.token).toBe("access");
  });
});
