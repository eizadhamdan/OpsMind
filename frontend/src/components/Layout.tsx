import {
  Activity, BookOpen, Brain, CheckSquare, Database, FileText, FlaskConical, Gauge, GitBranch, LayoutDashboard, LogOut, Moon,
  Network, Scale, Search, Settings, ShieldCheck, Sun, Ticket, Workflow,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useNavigate } from "react-router-dom";

import { auth } from "@/lib/api";
import { cn } from "@/lib/utils";

const NAV = [
  { group: "Operate", items: [
    { to: "/", label: "Dashboard", icon: LayoutDashboard },
    { to: "/investigate", label: "Investigate", icon: Brain },
    { to: "/runs", label: "Runs", icon: Workflow },
    { to: "/incidents", label: "Incidents", icon: Activity },
    { to: "/tickets", label: "Ticket triage", icon: Ticket },
    { to: "/approvals", label: "Approvals", icon: CheckSquare },
  ] },
  { group: "Knowledge", items: [
    { to: "/documents", label: "Documents", icon: FileText },
    { to: "/search", label: "Retrieval lab", icon: Search },
    { to: "/graph", label: "Knowledge graph", icon: Network },
    { to: "/memory", label: "Memory", icon: Database },
  ] },
  { group: "Judgment & policy", items: [
    { to: "/judgments", label: "Judgment lab", icon: Scale },
    { to: "/policies", label: "Policy simulator", icon: ShieldCheck },
  ] },
  { group: "Platform", items: [
    { to: "/traces", label: "Trace explorer", icon: GitBranch },
    { to: "/benchmarks", label: "Benchmarks", icon: FlaskConical },
    { to: "/data", label: "Data", icon: Gauge },
    { to: "/settings", label: "Models & settings", icon: Settings },
    { to: "/how-it-works", label: "How it works", icon: BookOpen },
  ] },
];

export function Layout() {
  const nav = useNavigate();
  const [dark, setDark] = useState(() => localStorage.getItem("opsmind.theme") === "dark");
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("opsmind.theme", dark ? "dark" : "light");
  }, [dark]);

  return (
    <div className="ops-shell flex min-h-screen">
      <aside className="ops-sidebar sticky top-0 flex h-screen w-60 shrink-0 flex-col border-r bg-card">
        <div className="ops-brand flex items-center gap-2 px-5 py-4">
          <div className="ops-brand-mark flex h-8 w-8 items-center justify-center rounded-lg bg-primary font-bold text-primary-foreground">O</div>
          <div className="ops-brand-copy">
            <div className="ops-brand-title font-semibold leading-tight">OpsMind</div>
            <div className="text-[11px] text-muted-foreground">Engineering intelligence</div>
          </div>
        </div>
        <nav className="ops-nav flex-1 overflow-y-auto px-3 pb-4">
          {NAV.map((g) => (
            <div key={g.group} className="ops-nav-group mt-3">
              <div className="ops-nav-group-label px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">{g.group}</div>
              {g.items.map(({ to, label, icon: Icon }) => (
                <NavLink key={to} to={to} end={to === "/"}
                  title={label}
                  aria-label={label}
                  className={({ isActive }) => cn("ops-nav-link flex items-center gap-2 rounded-md px-2 py-1.5 text-sm",
                    isActive ? "is-active bg-primary/10 font-medium text-primary" : "is-inactive text-foreground/80 hover:bg-muted")}>
                  <Icon className="h-4 w-4" /> <span className="ops-nav-label">{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        <div className="ops-sidebar-footer flex items-center justify-between border-t px-3 py-2">
          <button className="ops-theme-toggle rounded-md p-2 hover:bg-muted" onClick={() => setDark(!dark)} title="Toggle theme" aria-label="Toggle theme">
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>
          <button className="ops-logout flex items-center gap-1 rounded-md p-2 text-sm hover:bg-muted" aria-label="Logout"
            onClick={() => { auth.clear(); nav("/login"); }}>
            <LogOut className="h-4 w-4" /> <span className="ops-logout-label">Logout</span>
          </button>
        </div>
      </aside>
      <main className="ops-main min-w-0 flex-1 p-6"><Outlet /></main>
    </div>
  );
}
