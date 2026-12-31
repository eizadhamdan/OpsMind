# OpsMind Frontend

The OpsMind frontend is a React single-page application for engineering operations. It provides the dashboard, investigation workflows, incident and ticket workspaces, document retrieval, approvals, memory, policy evaluation, observability, and benchmarks.

For the full platform architecture and system setup, see the [repository README](../README.md). For environment setup on Windows or Linux, see the [Windows guide](../scripts/windows/README.md) or [Linux guide](../scripts/linux/README.md).

## Requirements

- Node.js LTS and npm
- The OpsMind backend for authenticated, API-backed workflows
- PostgreSQL and any other services required by the backend configuration

The Vite development server proxies `/api` requests to `http://127.0.0.1:8000`. Configure or change this in [`vite.config.ts`](./vite.config.ts) if your backend listens elsewhere.

## Install and run

From the repository root, the platform setup scripts install frontend dependencies as part of the complete setup. To install or run the frontend by itself:

```powershell
cd frontend
npm ci
npm run dev
```

```bash
cd frontend
npm ci
npm run dev
```

Open <http://localhost:5173>. Keep the Vite process running in its terminal. In another terminal, start the backend from the repository root:

```powershell
uv run uvicorn opsmind.asgi:application --app-dir backend --host 127.0.0.1 --port 8000 --reload --reload-dir backend
```

The backend must be configured and migrated first. Follow its [README](../backend/README.md) or use the platform setup scripts. The default local login is `admin` / `admin`; change `OPSMIND_USERNAME` and `OPSMIND_PASSWORD` in the root `.env` before using a shared or deployed environment.

Without a reachable backend, the frontend can load the login page, but authenticated features and live data will not work.

## Available scripts

Run these commands from `frontend/`:

| Command | Purpose |
|---|---|
| `npm run dev` | Start the Vite development server on port 5173 |
| `npm run build` | Bundle production frontend assets with Vite |
| `npm run preview` | Serve the built frontend locally for a production-style check |
| `npm run typecheck` | Run TypeScript without emitting files |
| `npm test` | Run the Vitest suite once |
| `npm run test:watch` | Run Vitest in watch mode |

Production hosting must serve the built frontend and route `/api` requests to the backend. Vite's development proxy is not a production API gateway.

## Application structure

```text
src/
  App.tsx                  Route table and authenticated route guard
  main.tsx                 React root, router, and TanStack Query client
  components/
    Layout.tsx             Navigation shell, breadcrumbs, theme toggle, command palette
    ui/                    Shared buttons, cards, badges, tables, tabs, and form controls
    RunView.tsx             Reusable live investigation/run view
    Charts.tsx              Shared chart-spec renderer
  features/                Page-level feature components
  lib/
    api.ts                 Fetch client, JWT handling, JSON helpers, pagination helper
    sse.ts                 Server-sent event helpers used by live run views
    utils.ts               Formatting and common UI helpers
  styles/
    theme.css              Light and dark design tokens
    base.css               Global typography, focus, and document defaults
    layout.css             Application shell and navigation styles
    components.css         Shared component styling
    pages.css              Shared page header and content styling
    login.css              Login-screen styling
  test/                    Vitest setup, providers, and frontend tests
```

The `@` import alias resolves to `src/`. Tailwind is configured in [`tailwind.config.js`](./tailwind.config.js).

## Routes and main areas

Routes are declared in [`src/App.tsx`](./src/App.tsx). Authenticated pages are rendered inside the shared layout.

| Route | Feature |
|---|---|
| `/` | Operations dashboard |
| `/investigate` | Start an investigation or another supported workflow |
| `/runs`, `/runs/:id` | Browse runs and inspect run details/events |
| `/incidents`, `/incidents/:key` | Search incidents and inspect telemetry, logs, and related runs |
| `/tickets` | Triage tickets |
| `/approvals` | Review approvals, internal issues, and audit history |
| `/documents`, `/documents/:id` | Upload, browse, and inspect indexed document versions |
| `/search` | Compare knowledge retrieval strategies |
| `/graph` | Explore the knowledge graph |
| `/memory` | Browse, recall, and maintain operational memories |
| `/judgments` | Compare judgment backends and their results |
| `/policies` | Simulate deterministic policy decisions |
| `/traces`, `/traces/:id` | Inspect operational and model traces |
| `/benchmarks` | Run evaluation suites and inspect results |
| `/data` | Generate or fetch operational datasets |
| `/settings` | Configure model preferences and inspect usage |
| `/how-it-works` | Explore the platform architecture |

## API, authentication, and data fetching

- The frontend calls the relative `/api` path. During development, Vite forwards it to the backend at `127.0.0.1:8000`.
- Login exchanges the configured username and password for JWT access and refresh tokens. The shared client in [`src/lib/api.ts`](./src/lib/api.ts) attaches the access token, refreshes it after an eligible `401`, and redirects to login when authentication expires.
- The client uses TanStack Query for server-state caching and invalidation. `rows()` unwraps either list responses or paginated `results`.
- Run views use server-sent events to show live progress; the backend needs to run under ASGI/uvicorn for reliable streaming.
- The layout's theme toggle stores the selected light/dark mode in browser local storage.
- API errors are surfaced to the page-level query or mutation state. A backend connection and valid JWT are required for live features.

The API is grouped under `/api/`: `ops`, `agents`, `knowledge`, `memory`, `judgments`, `policies`, `workflows`, `traces`, `evaluation`, and `models`. See the [backend API overview](../backend/README.md#api-overview).

## Design system

Shared color, radius, and surface tokens live in `src/styles/theme.css`; the global font stack prefers Inter and falls back to system UI fonts. Shared controls and surfaces use the `ops-*` classes in `src/styles/`. Use the shared UI components and Tailwind semantic tokens (`bg-card`, `text-muted-foreground`, `border-border`, `text-primary`) when extending the interface so light and dark themes stay consistent.

## Tests

Frontend tests use Vitest, jsdom, and Testing Library. API calls are stubbed in feature tests; tests do not require a live backend.

```powershell
npm test
npm run typecheck
npm run build
```

Tests are under `src/test/`. Put UI tests there, use the helpers in `testUtils.tsx` for router and query providers, and run a focused test with:

```powershell
npm test -- --run src/test/dashboard.test.tsx
```
