import userEvent from "@testing-library/user-event";
import { screen } from "@testing-library/react";
import { Route, Routes } from "react-router-dom";

import { Layout } from "@/components/Layout";
import { auth } from "@/lib/api";
import { renderWithProviders } from "./testUtils";

describe("Layout", () => {
  beforeEach(() => {
    localStorage.clear();
  });

  it("renders navigation groups and switches theme", async () => {
    const user = userEvent.setup();
    auth.set("token", "refresh");

    renderWithProviders(
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<div>Page content</div>} />
        </Route>
      </Routes>,
    );

    expect(screen.getByText("OpsMind")).toBeInTheDocument();
    expect(screen.getByRole("navigation")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Dashboard" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Benchmarks" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Toggle theme" }));
    expect(document.documentElement).toHaveClass("dark");
  });

  it("clears authentication and navigates to login on logout", async () => {
    const user = userEvent.setup();
    auth.set("token", "refresh");

    renderWithProviders(
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<div>Protected page</div>} />
        </Route>
        <Route path="/login" element={<div>Login page</div>} />
      </Routes>,
    );

    await user.click(screen.getByRole("button", { name: "Logout" }));

    expect(auth.token).toBeNull();
    expect(await screen.findByText("Login page")).toBeInTheDocument();
  });
});
