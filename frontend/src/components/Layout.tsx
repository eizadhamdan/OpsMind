import {
  Activity, BookOpen, Brain, CheckSquare, ChevronRight, Clock3, Command, Database, FileText, FlaskConical, Gauge, GitBranch, LayoutDashboard, LogOut, Moon,
  Network, Scale, Search, Settings, ShieldCheck, Sun, Ticket, Workflow,
} from "lucide-react";
import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";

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

const RECENT_KEY = "opsmind.recent-routes";
const NAV_ITEMS = NAV.flatMap((group) => group.items);
const ROUTE_LABELS = new Map(NAV_ITEMS.map(({ to, label }) => [to, label]));

function readRecentRoutes(): string[] {
  const saved = localStorage.getItem(RECENT_KEY);
  if (!saved) return [];
  try {
    const parsed: unknown = JSON.parse(saved);
    return Array.isArray(parsed) ? parsed.filter((route): route is string => typeof route === "string" && route.startsWith("/")) : [];
  } catch {
    return [];
  }
}

export function Layout() {
  const nav = useNavigate();
  const location = useLocation();
  const [dark, setDark] = useState(() => localStorage.getItem("opsmind.theme") === "dark");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [paletteQuery, setPaletteQuery] = useState("");
  const [recentRoutes, setRecentRoutes] = useState(readRecentRoutes);
  useEffect(() => {
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("opsmind.theme", dark ? "dark" : "light");
  }, [dark]);

  useEffect(() => {
    setRecentRoutes((current) => {
      const next = [location.pathname, ...current.filter((route) => route !== location.pathname)].slice(0, 6);
      localStorage.setItem(RECENT_KEY, JSON.stringify(next));
      return next;
    });
  }, [location.pathname]);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((open) => !open);
      } else if (event.key === "Escape") {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const crumbs = location.pathname.split("/").filter(Boolean).reduce<Array<{ path: string; label: string }>>((items, segment) => {
    const path = `${items[items.length - 1]?.path ?? ""}/${segment}`;
    const label = ROUTE_LABELS.get(path) ?? segment;
    items.push({ path, label });
    return items;
  }, [{ path: "", label: "Dashboard" }]);
  const filteredItems = NAV_ITEMS.filter(({ label, to }) => `${label} ${to}`.toLowerCase().includes(paletteQuery.toLowerCase()));
  const recentItems = recentRoutes
    .filter((route) => route !== location.pathname)
    .map((route) => ({ route, label: ROUTE_LABELS.get(route) ?? route.split("/").filter(Boolean).join(" / ") }))
    .slice(0, 5);

  const openRoute = (route: string) => {
    nav(route);
    setPaletteOpen(false);
    setPaletteQuery("");
  };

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
      <main className="ops-main min-w-0 flex-1 p-6">
        <div className="ops-utility-bar" aria-label="Page tools">
          <nav className="ops-breadcrumbs" aria-label="Breadcrumb">
            {crumbs.map((crumb, index) => (
              <span className="ops-breadcrumb-item" key={crumb.path || "home"}>
                {index > 0 && <ChevronRight aria-hidden="true" />}
                {index === crumbs.length - 1
                  ? <span aria-current="page">{crumb.label}</span>
                  : <button onClick={() => nav(crumb.path || "/")}>{crumb.label}</button>}
              </span>
            ))}
          </nav>
          <button className="ops-palette-trigger" onClick={() => setPaletteOpen(true)} aria-label="Open command palette">
            <Search aria-hidden="true" />
            <span>Search pages and actions</span>
            <kbd>Ctrl K</kbd>
          </button>
        </div>
        <Outlet />
      </main>
      {paletteOpen && (
        <div className="ops-palette-backdrop" onMouseDown={(event) => event.target === event.currentTarget && setPaletteOpen(false)}>
          <section className="ops-palette" role="dialog" aria-modal="true" aria-labelledby="ops-palette-title">
            <h2 id="ops-palette-title" className="sr-only">Search pages and actions</h2>
            <div className="ops-palette-search">
              <Search aria-hidden="true" />
              <input
                autoFocus
                value={paletteQuery}
                onChange={(event) => setPaletteQuery(event.target.value)}
                placeholder="Search pages and actions…"
                aria-label="Search pages and actions"
              />
              <kbd>ESC</kbd>
            </div>
            <div className="ops-palette-results">
              {!paletteQuery && recentItems.length > 0 && (
                <div className="ops-palette-group">
                  <div className="ops-palette-label"><Clock3 aria-hidden="true" /> Recently viewed</div>
                  {recentItems.map(({ route, label }) => (
                    <button className="ops-palette-option" key={route} onClick={() => openRoute(route)}>
                      <Clock3 aria-hidden="true" /><span>{label}</span><span className="ops-palette-path">{route}</span>
                    </button>
                  ))}
                </div>
              )}
              {filteredItems.length > 0 && (
                <div className="ops-palette-group">
                  <div className="ops-palette-label"><Command aria-hidden="true" /> Pages</div>
                  {filteredItems.map(({ to, label, icon: Icon }) => (
                    <button className="ops-palette-option" key={to} onClick={() => openRoute(to)}>
                      <Icon aria-hidden="true" /><span>{label}</span><span className="ops-palette-path">{to}</span>
                    </button>
                  ))}
                </div>
              )}
              {filteredItems.length === 0 && <p className="ops-palette-empty">No matching pages. Try a different search.</p>}
            </div>
            <div className="ops-palette-footer">
              <button onClick={() => { setDark((value) => !value); setPaletteOpen(false); }}>
                {dark ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
                Switch to {dark ? "light" : "dark"} mode
              </button>
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
