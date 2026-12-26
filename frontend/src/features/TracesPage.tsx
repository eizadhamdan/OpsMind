import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get } from "@/lib/api";
import { cn, shortId } from "@/lib/utils";

const KIND_COLOR: Record<string, string> = { node: "bg-teal-500", tool: "bg-indigo-500", action: "bg-pink-500", llm: "bg-amber-500" };

export default function TracesPage() {
  const { id } = useParams();
  const nav = useNavigate();
  const { data: runs = [] } = useQuery({ queryKey: ["runs"], queryFn: () => get("/agents/runs/") });
  const { data: t } = useQuery({ queryKey: ["trace", id], queryFn: () => get(`/traces/${id}/`), enabled: !!id });
  const [step, setStep] = useState<any>(null);
  if (!id) {
    return (
      <div>
        <PageHeader title="Trace explorer" description="Pick a run to inspect every model call, judgment, rule, tool and approval." />
        <Card><CardContent className="space-y-1 pt-4">
          {runs.map((r: any) => (
            <button key={r.id} className="flex w-full items-center justify-between rounded px-2 py-1.5 text-left text-sm hover:bg-muted" onClick={() => nav(`/traces/${r.id}`)}>
              <span><span className="font-mono text-xs">{shortId(r.id)}</span> {r.request.slice(0, 90)}</span><StatusBadge status={r.status} />
            </button>
          ))}
        </CardContent></Card>
      </div>
    );
  }
  if (!t) return <Empty>Loading trace…</Empty>;
  const a = t.answers;
  const t0 = t.steps.length ? new Date(t.steps[0].started_at).getTime() : 0;
  const total = Math.max(1, ...t.steps.map((s: any) => new Date(s.started_at).getTime() - t0 + s.latency_ms));
  return (
    <div className="space-y-4">
      <PageHeader title="Trace explorer" description={t.run?.request} actions={<Link className="text-sm text-primary" to={`/runs/${id}`}>open run →</Link>} />
      <div className="grid gap-3 md:grid-cols-4">
        {[["Execution time", `${(a.execution_time_ms / 1000).toFixed(1)} s`], ["Would-cost (paid tier)", `$${a.total_cost_usd}`],
          ["Tokens in / out", `${a.tokens.input_tokens} / ${a.tokens.output_tokens}`], ["Model calls", t.model_calls.length]].map(([k, v]) => (
          <Card key={k as string}><CardContent className="pt-4"><div className="text-xs text-muted-foreground">{k}</div><div className="text-xl font-semibold">{v}</div></CardContent></Card>
        ))}
      </div>
      <Card>
        <CardHeader><CardTitle className="text-sm">Timeline (waterfall)</CardTitle></CardHeader>
        <CardContent className="space-y-0.5">
          {t.steps.map((s: any) => {
            const left = ((new Date(s.started_at).getTime() - t0) / total) * 100;
            const width = Math.max(0.5, (s.latency_ms / total) * 100);
            return (
              <button key={s.id} onClick={() => setStep(s)} className="flex w-full items-center gap-2 text-left text-xs hover:bg-muted">
                <span className="w-44 truncate">{s.kind === "node" ? <b>{s.name}</b> : <span className="pl-3">{s.name}</span>}</span>
                <span className="relative h-3 flex-1"><span className={cn("absolute h-3 rounded", KIND_COLOR[s.kind] ?? "bg-slate-400", s.status === "error" && "bg-red-500")} style={{ left: `${left}%`, width: `${width}%` }} /></span>
                <span className="w-16 text-right tabular-nums">{Math.round(s.latency_ms)} ms</span>
              </button>
            );
          })}
        </CardContent>
      </Card>
      {step && <Card><CardHeader><CardTitle className="text-sm">{step.kind}: {step.name} <StatusBadge status={step.status} /></CardTitle></CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-2 text-[11px]"><pre className="max-h-72 overflow-auto rounded bg-muted p-2">{JSON.stringify(step.input, null, 1)}</pre><pre className="max-h-72 overflow-auto rounded bg-muted p-2">{JSON.stringify(step.output, null, 1)}{step.error}</pre></CardContent></Card>}
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader><CardTitle className="text-sm">Which models were called? (with prompt versions)</CardTitle></CardHeader><CardContent>
          <Table><THead><TR><TH>Purpose</TH><TH>Model</TH><TH>Prompt</TH><TH>ms</TH><TH>Tokens</TH><TH /></TR></THead><TBody>
            {t.model_calls.map((c: any) => (
              <TR key={c.id}><TD className="text-xs">{c.purpose}</TD><TD className="text-xs">{c.model}{c.model !== c.requested && <Badge variant="warning" className="ml-1">fallback</Badge>}</TD>
                <TD className="text-[11px]">{c.prompt}</TD><TD className="text-xs">{c.latency_ms}</TD><TD className="text-xs">{c.input_tokens}/{c.output_tokens}</TD>
                <TD>{c.cache_hit ? <Badge variant="info">cache</Badge> : <StatusBadge status={c.status === "ok" ? "succeeded" : c.status} />}</TD></TR>
            ))}
          </TBody></Table>
        </CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">What judgments & probabilities were returned?</CardTitle></CardHeader><CardContent className="max-h-[420px] space-y-1 overflow-auto text-xs">
          {a.judgments.map((j: any, i: number) => (
            <div key={i} className="flex items-center justify-between gap-2 border-b py-1"><span><b>{j.question}</b> <span className="text-muted-foreground">({j.backend}, {j.subject})</span></span>
              <span>{typeof j.value === "number" ? j.value.toFixed(3) : String(j.value)} · conf {j.confidence} {j.abstained && <Badge variant="warning">abstain</Badge>}</span></div>
          ))}
        </CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">Which deterministic rules were triggered?</CardTitle></CardHeader><CardContent className="space-y-1 text-xs">
          {a.rules_triggered.map((r: any) => <div key={r.id}><b>{r.id}</b> {r.description} → {r.effect}</div>)}
          {a.action_rules.map((x: any, i: number) => <div key={i}><Badge variant="secondary">{x.action}</Badge> {x.outcome}: {x.triggered.map((r: any) => r.id).join(", ")}</div>)}
        </CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">Context, documents, tools & approvals</CardTitle></CardHeader><CardContent className="space-y-2 text-xs">
          <div><b>Context retrieved:</b> {JSON.stringify(a.context_retrieved)}</div>
          <div><b>Documents used:</b> {a.documents_used.join(" · ") || "–"}</div>
          <div><b>Tools called:</b> {a.tools_called.join(", ") || "–"}</div>
          <div><b>Why approval was requested:</b> {a.approval_reasons.map((r: any) => `${r.action}: ${r.reason} (${r.status})`).join(" | ") || "–"}</div>
        </CardContent></Card>
      </div>
    </div>
  );
}
