import { useQuery } from "@tanstack/react-query";
import {
  Activity, AlertTriangle, ArrowRight, CheckCircle2, CircleAlert, Clock3, FileText, FlaskConical, Network, Plus, ShieldAlert,
} from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { get, rows } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

type Incident = { key: string; title: string; status: string; severity: number; opened_at: string; service?: string };
type Run = { id: string; request: string; status: string; workflow: string; created_at: string };
type Approval = { id: string; run_id: string; action: { type?: string }; reason: string; requested_at: string };
type Document = { id: string; title: string; created_at: string; current_version?: { status: string; error?: string } };
type Service = { key: string; open_incidents: number };
type AuditEntry = { id: string; event: string; created_at: string; run_id?: string; actor?: string; details?: Record<string, unknown> };
type ActivityItem = { id: string; label: string; detail: string; date: string; href: string };

function activityLabel(event: string) {
  const labels: Record<string, string> = {
    "approval.requested": "Approval requested",
    "action.executed": "Action executed",
    "action.failed": "Action failed",
    "run.completed": "Investigation completed",
    "run.failed": "Investigation failed",
    "memory.consolidated": "Memory consolidated",
    "document.indexed": "Document indexed",
  };
  return labels[event] ?? event.replace(/[._]/g, " ");
}

export default function DashboardPage() {
  const statsQuery = useQuery({ queryKey: ["stats"], queryFn: () => get("/ops/stats/") });
  const incidentsQuery = useQuery({ queryKey: ["dashboard-incidents"], queryFn: () => get("/ops/incidents/?limit=100") });
  const criticalIncidentsQuery = useQuery({
    queryKey: ["dashboard-critical-incidents"],
    queryFn: () => get("/ops/incidents/?critical=true"),
  });
  const failedRunsQuery = useQuery({
    queryKey: ["dashboard-failed-investigations"],
    queryFn: () => get("/agents/runs/?status=failed&workflow=investigation"),
  });
  const approvalsQuery = useQuery({
    queryKey: ["dashboard-pending-approvals"],
    queryFn: () => get("/workflows/approvals/?status=pending"),
  });
  const documentsQuery = useQuery({ queryKey: ["dashboard-documents"], queryFn: () => get("/knowledge/documents/?limit=200") });
  const failedDocumentsQuery = useQuery({
    queryKey: ["dashboard-failed-documents"],
    queryFn: () => get("/knowledge/documents/?failed=true"),
  });
  const servicesQuery = useQuery({ queryKey: ["dashboard-services"], queryFn: () => get("/ops/services/") });
  const auditQuery = useQuery({ queryKey: ["dashboard-audit"], queryFn: () => get("/workflows/audit/") });

  const stats = statsQuery.data;
  const incidents = rows<Incident>(incidentsQuery.data);
  const criticalIncidents = rows<Incident>(criticalIncidentsQuery.data);
  const failedRuns = rows<Run>(failedRunsQuery.data);
  const approvals = rows<Approval>(approvalsQuery.data);
  const documents = rows<Document>(documentsQuery.data);
  const failedDocuments = rows<Document>(failedDocumentsQuery.data);
  const services = rows<Service>(servicesQuery.data);
  const audit = rows<AuditEntry>(auditQuery.data);

  const attention = [
    ...criticalIncidents.slice(0, 1).map((incident) => ({
      id: `incident-${incident.key}`,
      title: `${incident.key} · ${incident.title}${(stats?.critical_incidents ?? criticalIncidents.length) > 1 ? ` (+${(stats?.critical_incidents ?? criticalIncidents.length) - 1} more)` : ""}`,
      status: `Critical · SEV${incident.severity}`,
      action: "Investigate",
      href: `/investigate?incident=${encodeURIComponent(incident.key)}`,
      icon: AlertTriangle,
      variant: "danger" as const,
    })),
    ...failedRuns.slice(0, 1).map((run) => ({
      id: `run-${run.id}`,
      title: run.request,
      status: "Investigation failed",
      action: "Open run",
      href: `/runs/${run.id}`,
      icon: CircleAlert,
      variant: "danger" as const,
    })),
    ...approvals.slice(0, 1).map((approval) => ({
      id: `approval-${approval.id}`,
      title: approval.action?.type ?? "Action approval",
      status: "Awaiting approval",
      action: "Review",
      href: "/approvals",
      icon: Clock3,
      variant: "warning" as const,
    })),
    ...failedDocuments.slice(0, 1).map((document) => ({
      id: `document-${document.id}`,
      title: document.title,
      status: "Indexing failed",
      action: "View document",
      href: `/documents/${document.id}`,
      icon: FileText,
      variant: "danger" as const,
    })),
  ];

  const activity: ActivityItem[] = [
    ...audit.map((entry) => ({
      id: `audit-${entry.id}`,
      label: activityLabel(entry.event),
      detail: typeof entry.details?.action === "string" ? entry.details.action : entry.run_id ? `Run ${entry.run_id.slice(0, 8)}` : entry.actor ?? "OpsMind",
      date: entry.created_at,
      href: entry.run_id ? `/runs/${entry.run_id}` : "/approvals",
    })),
    ...incidents.slice(0, 5).map((incident) => ({
      id: `opened-${incident.key}`,
      label: "Incident created",
      detail: `${incident.key} · ${incident.title}`,
      date: incident.opened_at,
      href: `/incidents/${incident.key}`,
    })),
    ...documents.filter((document) => document.current_version?.status === "indexed").slice(0, 5).map((document) => ({
      id: `indexed-${document.id}`,
      label: "Document indexed",
      detail: document.title,
      date: document.created_at,
      href: `/documents/${document.id}`,
    })),
  ].sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime()).slice(0, 5);

  const metrics = [
    { label: "Open incidents", value: stats?.open_incidents, icon: Activity, href: "/incidents", tone: "text-primary" },
    { label: "Critical incidents", value: stats?.critical_incidents, icon: AlertTriangle, href: "/incidents", tone: "text-red-600" },
    { label: "Pending approvals", value: stats?.pending_approvals, icon: Clock3, href: "/approvals", tone: "text-amber-600" },
    { label: "Active investigations", value: stats?.active_investigations, icon: CircleAlert, href: "/runs", tone: "text-indigo-600" },
    { label: "Failed investigations", value: stats?.failed_investigations, icon: FileText, href: "/runs", tone: "text-red-600" },
  ];

  const loadErrors = [
    ["Summary", statsQuery.error],
    ["Incidents", incidentsQuery.error],
    ["Critical incidents", criticalIncidentsQuery.error],
    ["Investigations", failedRunsQuery.error],
    ["Approvals", approvalsQuery.error],
    ["Documents", documentsQuery.error],
    ["Failed document indexes", failedDocumentsQuery.error],
    ["Services", servicesQuery.error],
    ["Activity", auditQuery.error],
  ].filter(([, error]) => error).map(([label, error]) => `${label}: ${(error as Error).message}`);

  return (
    <div>
      <PageHeader title="Operations overview" description="Live operational data from incidents, investigations, approvals, and document indexing." />

      <section aria-label="Operational summary" className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
        {metrics.map(({ label, value, icon: Icon, href, tone }) => (
          <Link key={label} to={href} className="group">
            <Card className="h-full transition-colors group-hover:border-primary/40">
              <CardContent className="flex items-center justify-between gap-3 pt-4">
                <div>
                  <p className="text-xs text-muted-foreground">{label}</p>
                  <p className="mt-1 text-2xl font-semibold tabular-nums">{value ?? "—"}</p>
                </div>
                <Icon aria-hidden="true" className={`h-5 w-5 shrink-0 ${tone}`} />
              </CardContent>
            </Card>
          </Link>
        ))}
      </section>

      {loadErrors.length > 0 && (
        <div role="alert" className="mb-4 rounded-md border border-destructive/30 bg-destructive/5 px-3 py-2 text-sm text-destructive">
          Could not load some dashboard data: {loadErrors.join(" · ")}
        </div>
      )}

      <section aria-labelledby="attention-title" className="mb-4">
        <Card className="border-amber-500/30">
          <CardHeader className="flex-row items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <ShieldAlert aria-hidden="true" className="h-5 w-5 text-amber-600" />
              <CardTitle id="attention-title" className="text-base">Attention required</CardTitle>
              {attention.length > 0 && <Badge variant="danger">{attention.length}</Badge>}
            </div>
            <Link to="/incidents" className="inline-flex items-center gap-1 text-xs text-primary hover:underline">
              All incidents <ArrowRight aria-hidden="true" className="h-3.5 w-3.5" />
            </Link>
          </CardHeader>
          <CardContent className="space-y-2">
            {attention.map((item) => {
              const Icon = item.icon;
              return (
                <div key={item.id} className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border bg-background/60 px-3 py-2">
                  <Icon aria-hidden="true" className={`h-4 w-4 shrink-0 ${item.variant === "warning" ? "text-amber-600" : "text-red-600"}`} />
                  <span className="min-w-0 flex-1 truncate text-sm font-medium">{item.title}</span>
                  <Badge variant={item.variant}>{item.status}</Badge>
                  <Button asChild size="sm" variant="outline"><Link to={item.href}>{item.action}</Link></Button>
                </div>
              );
            })}
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2 rounded-md border border-dashed px-3 py-2">
              <ShieldAlert aria-hidden="true" className="h-4 w-4 shrink-0 text-muted-foreground" />
              <span className="min-w-0 flex-1 text-sm">Unresolved security alerts</span>
              <Badge variant="outline">Alert feed not configured</Badge>
              <Button asChild size="sm" variant="outline"><Link to="/policies">Review policies</Link></Button>
            </div>
            {attention.length === 0 && !loadErrors.length && !criticalIncidentsQuery.isLoading && !failedRunsQuery.isLoading && !approvalsQuery.isLoading && !failedDocumentsQuery.isLoading && (
              <p className="px-1 pt-1 text-sm text-muted-foreground">
                No current critical incidents, failed investigations, pending approvals, or indexing failures.
              </p>
            )}
          </CardContent>
        </Card>
      </section>

      <div className="grid gap-4 lg:grid-cols-[1.15fr_0.85fr]">
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle className="text-sm">Service health</CardTitle>
            <span className="text-xs text-muted-foreground">Incident-based status · not live telemetry</span>
          </CardHeader>
          <CardContent className="space-y-2">
            {services.slice(0, 6).map((service) => (
              <div key={service.key} className="flex items-center justify-between gap-3 border-b pb-2 last:border-0 last:pb-0">
                <span className="truncate text-sm font-medium">{service.key}</span>
                <Badge variant={service.open_incidents > 0 ? "warning" : "success"}>
                  {service.open_incidents > 0 ? `${service.open_incidents} active incident${service.open_incidents === 1 ? "" : "s"}` : "No open incidents"}
                </Badge>
              </div>
            ))}
            {services.length === 0 && <p className="text-sm text-muted-foreground">No services registered.</p>}
          </CardContent>
        </Card>

        <Card>
          <CardHeader><CardTitle className="text-sm">Recent activity</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            {activity.map((item) => (
              <Link key={item.id} to={item.href} className="flex items-start gap-2 rounded-md px-1 py-1 hover:bg-muted/60">
                <CheckCircle2 aria-hidden="true" className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
                <span className="min-w-0 flex-1">
                  <span className="block text-sm font-medium">{item.label}</span>
                  <span className="block truncate text-xs text-muted-foreground">{item.detail}</span>
                </span>
                <time className="shrink-0 text-[11px] text-muted-foreground">{fmtDate(item.date)}</time>
              </Link>
            ))}
            {activity.length === 0 && <p className="text-sm text-muted-foreground">No recent activity.</p>}
          </CardContent>
        </Card>
      </div>

      <section aria-label="Quick actions" className="mt-4">
        <Card>
          <CardHeader><CardTitle className="text-sm">Quick actions</CardTitle></CardHeader>
          <CardContent className="flex flex-wrap gap-2">
            <Button asChild><Link to="/investigate"><Plus aria-hidden="true" className="h-4 w-4" />New investigation</Link></Button>
            <Button asChild variant="outline"><Link to="/incidents"><Activity aria-hidden="true" className="h-4 w-4" />Browse incidents</Link></Button>
            <Button asChild variant="outline"><Link to="/documents"><FileText aria-hidden="true" className="h-4 w-4" />Upload documents</Link></Button>
            <Button asChild variant="outline"><Link to="/benchmarks"><FlaskConical aria-hidden="true" className="h-4 w-4" />Run benchmarks</Link></Button>
            <Button asChild variant="outline"><Link to="/graph"><Network aria-hidden="true" className="h-4 w-4" />Explore knowledge graph</Link></Button>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
