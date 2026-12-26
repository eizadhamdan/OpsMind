import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Bar, BarChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get, rows } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

export default function DashboardPage() {
  const { data: stats } = useQuery({ queryKey: ["stats"], queryFn: () => get("/ops/stats/") });
  const { data: health } = useQuery({ queryKey: ["health"], queryFn: () => get("/health/") });
  const { data: runs = [] } = useQuery({ queryKey: ["runs"], queryFn: () => get("/agents/runs/") });
  const { data: usage } = useQuery({ queryKey: ["usage"], queryFn: () => get("/models/usage/") });
  const { data: incidents } = useQuery({ queryKey: ["incidents", "open"], queryFn: () => get("/ops/incidents/?status=open&limit=8") });

  return (
    <div>
      <PageHeader title="Dashboard" description="One platform, six engines: knowledge, memory, judgment, reasoning, execution & policy, infrastructure." />
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {stats && Object.entries<number>(stats).map(([k, v]) => (
          <Card key={k}><CardContent className="pt-4"><div className="text-xs text-muted-foreground">{k.replace(/_/g, " ")}</div><div className="text-2xl font-semibold">{v}</div></CardContent></Card>
        ))}
      </div>
      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-sm">Recent agent runs</CardTitle></CardHeader>
          <CardContent>
            <Table>
              <THead><TR><TH>Request</TH><TH>Workflow</TH><TH>Status</TH><TH>Created</TH></TR></THead>
              <TBody>
                {runs.slice(0, 8).map((r: any) => (
                  <TR key={r.id}>
                    <TD><Link className="text-primary hover:underline" to={`/runs/${r.id}`}>{r.request.slice(0, 70)}</Link></TD>
                    <TD><Badge variant="secondary">{r.workflow}</Badge></TD>
                    <TD><StatusBadge status={r.status} /></TD>
                    <TD className="text-xs text-muted-foreground">{fmtDate(r.created_at)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Service health</CardTitle></CardHeader>
          <CardContent className="space-y-1.5 text-sm">
            {health && Object.entries<any>(health).map(([k, v]) => (
              <div key={k} className="flex items-center justify-between gap-2">
                <span>{k}</span>
                <span className="truncate text-right text-xs text-muted-foreground" title={v.detail}><Badge variant={v.ok ? "success" : "danger"}>{v.ok ? "ok" : "down"}</Badge> {String(v.detail).slice(0, 28)}</span>
              </div>
            ))}
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-sm">Model calls by model</CardTitle></CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={usage?.by_model ?? []}>
                <XAxis dataKey="model_used" fontSize={10} /><YAxis fontSize={11} /><Tooltip />
                <Bar dataKey="calls" fill="#0d9488" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Open incidents</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {rows(incidents).map((i: any) => (
              <div key={i.key} className="flex items-center justify-between gap-2">
                <Link to={`/incidents/${i.key}`} className="truncate text-primary hover:underline">{i.key} · {i.title}</Link>
                <Badge variant="danger">SEV{i.severity}</Badge>
              </div>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
