import userEvent from "@testing-library/user-event";
import { fireEvent, screen } from "@testing-library/react";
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
    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toBeInTheDocument();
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

  it("opens the command palette with Ctrl+K and keeps recently viewed routes", async () => {
    const user = userEvent.setup();
    auth.set("token", "refresh");

    renderWithProviders(
      <Routes>
        <Route element={<Layout />}>
          <Route path="incidents/:key" element={<div>Incident view</div>} />
          <Route path="runs" element={<div>Runs view</div>} />
        </Route>
      </Routes>,
      { route: "/incidents/INC-1" },
    );

    expect(screen.getByRole("navigation", { name: "Breadcrumb" })).toHaveTextContent("Incidents");
    expect(screen.getByText("INC-1")).toHaveAttribute("aria-current", "page");

    fireEvent.keyDown(window, { key: "k", ctrlKey: true });
    const search = screen.getByRole("textbox", { name: "Search pages and actions" });
    expect(search).toHaveFocus();
    await user.type(search, "Runs");
    await user.click(screen.getByRole("button", { name: /Runs/ }));

    expect(screen.getByText("Runs view")).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open command palette" }));
    expect(screen.getByText("Recently viewed")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /incidents \/ INC-1/ })).toBeInTheDocument();
  });
});
