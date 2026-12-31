import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { CartesianGrid, Legend, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get, post, rows } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

export function IncidentsPage() {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("all");
  const [offset, setOffset] = useState(0);
  const { data } = useQuery({
    queryKey: ["incidents", q, status, offset],
    queryFn: () => get(`/ops/incidents/?limit=50&offset=${offset}&q=${encodeURIComponent(q)}${status !== "all" ? `&status=${status}` : ""}`),
  });
  return (
    <div>
      <PageHeader title="Incidents" description="Historical and open incidents (synthetic + public postmortems)." />
      <div className="mb-3 flex gap-2">
        <Input placeholder="search…" value={q} onChange={(e) => { setQ(e.target.value); setOffset(0); }} className="max-w-xs" />
        <Select className="w-48" value={status} onChange={(v) => { setStatus(v); setOffset(0); }}
          options={["all", "open", "investigating", "mitigated", "resolved"].map((s) => ({ value: s, label: s }))} />
      </div>
      <Card><CardContent className="pt-4">
        <Table>
          <THead><TR><TH>Key</TH><TH>Title</TH><TH>Service</TH><TH>Release</TH><TH>Severity</TH><TH>Status</TH><TH>Opened</TH></TR></THead>
          <TBody>
            {rows(data).map((i: any) => (
              <TR key={i.key}>
                <TD><Link className="text-primary" to={`/incidents/${i.key}`}>{i.key}</Link></TD>
                <TD className="max-w-md truncate">{i.title}</TD>
                <TD className="text-xs">{i.service ?? "–"}</TD>
                <TD className="text-xs">{i.release ?? "–"}</TD>
                <TD><Badge variant={i.severity <= 2 ? "danger" : "secondary"}>SEV{i.severity}</Badge></TD>
                <TD><StatusBadge status={i.status} /></TD>
                <TD className="text-xs text-muted-foreground">{fmtDate(i.opened_at)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
        <div className="mt-3 flex justify-between text-sm">
          <Button variant="outline" size="sm" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 50))}>Previous</Button>
          <span className="text-muted-foreground">{data?.count ?? 0} incidents</span>
          <Button variant="outline" size="sm" disabled={!data?.next} onClick={() => setOffset(offset + 50)}>Next</Button>
        </div>
      </CardContent></Card>
    </div>
  );
}

export function IncidentDetailPage() {
  const { key } = useParams();
  const nav = useNavigate();
  const { data: inc } = useQuery({ queryKey: ["incident", key], queryFn: () => get(`/ops/incidents/${key}/`) });
  const { data: tel = [] } = useQuery({ queryKey: ["telemetry", key], queryFn: () => get(`/ops/incidents/${key}/telemetry/`) });
  const { data: similar = [] } = useQuery({
    queryKey: ["similar", key], enabled: !!inc,
    queryFn: () => post("/knowledge/similar-incidents/", { text: `${inc.title}\n${inc.description}`, exclude: key, k: 5 }),
  });
  const { data: runs = [] } = useQuery({ queryKey: ["runs", key], queryFn: () => get(`/agents/runs/?incident_key=${key}`) });
  if (!inc) return null;
  const metric = tel[0]?.metric;
  const series = tel.map((p: any) => ({ t: new Date(p.ts).toLocaleString([], { month: "short", day: "numeric", hour: "2-digit" }), value: p.value }));
  return (
    <div>
      <PageHeader title={`${inc.key} · ${inc.title}`} description={`${inc.service ?? ""} ${inc.component ? "· " + inc.component : ""}`}
        actions={<>
          <Button onClick={() => nav(`/investigate?incident=${inc.key}`)}>Investigate</Button>
          <Button variant="outline" onClick={() => nav(`/investigate?incident=${inc.key}&workflow=remediation`)}>Remediate</Button>
        </>} />
      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-sm">Description</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            <p>{inc.description}</p>
            <div className="flex flex-wrap gap-2"><StatusBadge status={inc.status} /><Badge variant="danger">SEV{inc.severity}</Badge>
              {inc.release && <Badge variant="info">after release {inc.release}</Badge>}{inc.sla_breached && <Badge variant="warning">SLA breached</Badge>}
              {inc.customer && <Badge variant="secondary">{inc.customer}</Badge>}</div>
            {inc.root_cause && <p className="text-xs"><b>Root cause:</b> {inc.root_cause}</p>}
            {inc.resolution && <p className="text-xs"><b>Resolution:</b> {inc.resolution}</p>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Ground-truth labels (for benchmarks)</CardTitle></CardHeader>
          <CardContent><pre className="text-[11px]">{JSON.stringify(inc.labels, null, 2)}</pre></CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-sm">Telemetry: {metric}</CardTitle></CardHeader>
          <CardContent className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={series}>
                <CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="t" fontSize={10} minTickGap={30} /><YAxis fontSize={11} /><Tooltip /><Legend />
                <ReferenceLine x={series[24]?.t} stroke="#ef4444" strokeDasharray="4 4" label={{ value: "opened", fontSize: 10 }} />
                <Line dataKey="value" name={metric} stroke="hsl(var(--primary))" dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Similar incidents (vector search)</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {similar.map((s: any) => (
              <div key={s.key}><Link className="text-primary" to={`/incidents/${s.key}`}>{s.key}</Link> <span className="text-xs text-muted-foreground">sim {s.similarity}</span><div className="text-xs">{s.title}</div></div>
            ))}
          </CardContent>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle className="text-sm">Logs</CardTitle></CardHeader>
          <CardContent className="space-y-0.5 font-mono text-[11px]">
            {inc.logs.map((l: any, i: number) => <div key={i}><span className="text-muted-foreground">{l.ts}</span> <b>{l.level}</b> {l.message}</div>)}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Runs on this incident</CardTitle></CardHeader>
          <CardContent className="space-y-1 text-sm">
            {runs.map((r: any) => <div key={r.id} className="flex justify-between"><Link className="text-primary" to={`/runs/${r.id}`}>{r.workflow}</Link><StatusBadge status={r.status} /></div>)}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
