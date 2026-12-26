import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Circle, Loader2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { EvidenceCard } from "@/components/Evidence";
import { Markdown } from "@/components/Markdown";
import { JudgmentGrid, ProbabilityBars } from "@/components/Probability";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Empty } from "@/components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { get, post } from "@/lib/api";
import { useRunEvents } from "@/lib/sse";
import { pct } from "@/lib/utils";

function Timeline({ events, nodes }: { events: any[]; nodes: string[] }) {
  const started = new Set(events.filter((e) => e.type === "node_started").map((e) => e.payload.node));
  const finished = new Set(events.filter((e) => e.type === "node_finished").map((e) => e.payload.node));
  const failed = events.some((e) => e.type === "run_failed");
  return (
    <ol className="space-y-1">
      {nodes.map((n) => {
        const done = finished.has(n);
        const running = started.has(n) && !done;
        return (
          <li key={n} className="flex items-center gap-2 text-sm">
            {done ? <CheckCircle2 className="h-4 w-4 text-emerald-500" /> : running ? (failed ? <XCircle className="h-4 w-4 text-red-500" /> : <Loader2 className="h-4 w-4 animate-spin text-primary" />) : <Circle className="h-4 w-4 text-muted-foreground" />}
            <span className={done ? "" : "text-muted-foreground"}>{n.replace(/_/g, " ")}</span>
          </li>
        );
      })}
    </ol>
  );
}

function Approvals({ runId, onDone }: { runId: string; onDone: () => void }) {
  const { data: approvals = [], refetch } = useQuery({ queryKey: ["approvals", runId], queryFn: () => get(`/workflows/approvals/?run_id=${runId}`) });
  const [notes, setNotes] = useState<Record<string, string>>({});
  const pending = approvals.filter((a: any) => a.status === "pending");
  if (!approvals.length) return null;
  const decide = async (approved: boolean) => {
    const decisions: Record<string, any> = {};
    pending.forEach((a: any) => { decisions[a.id] = { approved, note: notes[a.id] ?? "" }; });
    await post("/workflows/approvals/decide/", { run_id: runId, decisions });
    await refetch();
    onDone();
  };
  return (
    <Card className="border-amber-400/60">
      <CardHeader><CardTitle className="text-sm">Human approval</CardTitle></CardHeader>
      <CardContent className="space-y-3">
        {approvals.map((a: any) => (
          <div key={a.id} className="rounded-md border p-3 text-sm">
            <div className="flex items-center justify-between">
              <div className="font-medium">{a.action.type} <span className="text-xs text-muted-foreground">{JSON.stringify(a.action.params)}</span></div>
              <StatusBadge status={a.status} />
            </div>
            <div className="mt-1 text-xs text-muted-foreground">{a.action.justification}</div>
            <div className="mt-1 text-xs"><b>Why approval:</b> {a.reason}</div>
            {a.status === "pending" && (
              <Input className="mt-2" placeholder="note (optional)" value={notes[a.id] ?? ""} onChange={(e) => setNotes({ ...notes, [a.id]: e.target.value })} />
            )}
          </div>
        ))}
        {pending.length > 0 && (
          <div className="flex gap-2">
            <Button onClick={() => decide(true)}>Approve all & resume</Button>
            <Button variant="outline" onClick={() => decide(false)}>Reject all & resume</Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

export function RunView({ runId }: { runId: string }) {
  const qc = useQueryClient();
  const { events, ended } = useRunEvents(runId);
  const { data: run, refetch } = useQuery({ queryKey: ["run", runId], queryFn: () => get(`/agents/runs/${runId}/`), refetchInterval: ended ? false : 4000 });
  const { data: workflows = [] } = useQuery({ queryKey: ["workflows"], queryFn: () => get("/agents/workflows/") });
  useEffect(() => { refetch(); }, [events.length, refetch]);
  if (!run) return <Empty>Loading run…</Empty>;
  const s = run.state_summary ?? {};
  const nodes = workflows.find((w: any) => w.key === run.workflow)?.nodes ?? [];
  const toolEvents = events.filter((e) => e.type === "tool_call" || e.type === "tool_result");
  const meta = s.judgment_meta ?? {};

  return (
    <div className="grid gap-4 lg:grid-cols-[260px_1fr]">
      <div className="space-y-4">
        <Card>
          <CardHeader><CardTitle className="text-sm">Run</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            <div className="flex items-center justify-between"><span className="text-muted-foreground">status</span><StatusBadge status={run.status} /></div>
            <div className="flex items-center justify-between"><span className="text-muted-foreground">workflow</span><Badge variant="secondary">{run.workflow}</Badge></div>
            {run.incident_key && <div className="flex items-center justify-between"><span className="text-muted-foreground">incident</span><Link className="text-primary" to={`/incidents/${run.incident_key}`}>{run.incident_key}</Link></div>}
            <Link className="block text-xs text-primary hover:underline" to={`/traces/${run.id}`}>Open trace explorer →</Link>
            {run.error && <div className="rounded bg-red-500/10 p-2 text-xs text-red-600">{run.error}</div>}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Progress</CardTitle></CardHeader>
          <CardContent><Timeline events={events} nodes={nodes} /></CardContent>
        </Card>
        {s.plan && (
          <Card>
            <CardHeader><CardTitle className="text-sm">Plan</CardTitle></CardHeader>
            <CardContent>
              <ol className="space-y-1.5 text-xs">
                {s.plan.map((p: any) => (
                  <li key={p.id}><b>{p.id}.</b> {p.title} <Badge variant="outline" className="ml-1">{p.tool}</Badge></li>
                ))}
              </ol>
            </CardContent>
          </Card>
        )}
      </div>

      <div className="space-y-4">
        {run.status === "awaiting_approval" && <Approvals runId={runId} onDone={() => qc.invalidateQueries({ queryKey: ["run", runId] })} />}
        <Tabs defaultValue="report">
          <TabsList>
            <TabsTrigger value="report">Report</TabsTrigger>
            <TabsTrigger value="judgments">Judgments</TabsTrigger>
            <TabsTrigger value="evidence">Evidence ({s.evidence?.length ?? 0})</TabsTrigger>
            <TabsTrigger value="reasoning">Reasoning</TabsTrigger>
            <TabsTrigger value="policy">Policy & actions</TabsTrigger>
            <TabsTrigger value="memory">Memory</TabsTrigger>
            <TabsTrigger value="events">Live events</TabsTrigger>
          </TabsList>

          <TabsContent value="report">
            <Card><CardContent className="pt-4">{s.report?.markdown ? <Markdown>{s.report.markdown}</Markdown> : <Empty>The report appears when the run finishes.</Empty>}</CardContent></Card>
          </TabsContent>

          <TabsContent value="judgments" className="space-y-3">
            {meta.backend && <div className="text-xs text-muted-foreground">backend <b>{meta.backend}</b> · model <b>{meta.model}</b> · {meta.latency_ms} ms · abstain below confidence {meta.min_confidence}</div>}
            {s.judgments ? <JudgmentGrid judgments={s.judgments} threshold={meta.min_confidence} /> : <Empty>No judgments yet.</Empty>}
          </TabsContent>

          <TabsContent value="evidence" className="grid gap-3 xl:grid-cols-2">
            {(s.evidence ?? []).map((e: any) => <EvidenceCard key={e.id} e={e} />)}
            {(s.similar_incidents ?? []).length > 0 && (
              <Card className="xl:col-span-2">
                <CardHeader><CardTitle className="text-sm">Similar historical incidents</CardTitle></CardHeader>
                <CardContent className="space-y-2 text-sm">
                  {s.similar_incidents.map((i: any) => (
                    <div key={i.key} className="flex items-start justify-between gap-2 border-b pb-2 last:border-0">
                      <div><Link to={`/incidents/${i.key}`} className="font-medium text-primary">{i.key}</Link> {i.title}
                        <div className="text-xs text-muted-foreground">{i.root_cause || "root cause unknown"}</div></div>
                      <div className="text-right text-xs">
                        <div>sim {i.similarity}</div>
                        {s.verification?.same_failure?.[i.key] !== undefined && <div>P(same failure) {pct(s.verification.same_failure[i.key], 0)}</div>}
                      </div>
                    </div>
                  ))}
                </CardContent>
              </Card>
            )}
          </TabsContent>

          <TabsContent value="reasoning" className="space-y-3">
            {(s.hypotheses ?? []).map((h: any, i: number) => (
              <Card key={i}>
                <CardContent className="space-y-2 pt-4 text-sm">
                  <div className="flex items-start justify-between gap-2">
                    <div className="font-medium">{h.cause}</div>
                    {h.p_supported !== undefined && <Badge variant={h.p_supported >= 0.5 ? "success" : "warning"}>P(supported) {pct(h.p_supported, 0)}</Badge>}
                  </div>
                  <div className="text-xs text-muted-foreground">{h.mechanism} · component {h.component || "?"} · LLM likelihood {pct(h.likelihood, 0)}</div>
                  <div className="text-xs">supporting: {(h.supporting_evidence ?? []).join(", ") || "–"} · missing: {(h.missing_evidence ?? []).join("; ") || "–"}</div>
                </CardContent>
              </Card>
            ))}
            {s.verification && (
              <Card><CardContent className="pt-4 text-sm">
                <div className="flex items-center gap-2"><b>Verification</b><StatusBadge status={s.verification.verified ? "completed" : "pending"} /></div>
                <div className="mt-1 text-xs text-muted-foreground">P(evidence sufficient) {pct(s.verification.evidence_sufficient, 0)} · reflection iterations {s.iterations}</div>
              </CardContent></Card>
            )}
            <Card>
              <CardHeader><CardTitle className="text-sm">ReAct trajectory</CardTitle></CardHeader>
              <CardContent className="space-y-2">
                {(s.scratchpad ?? []).map((t: any, i: number) => (
                  <div key={i} className="rounded border p-2 text-xs">
                    <div><Badge variant="info">step {t.step}</Badge> <b>{t.tool}</b> <code>{JSON.stringify(t.args)}</code></div>
                    <pre className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap text-[11px] text-muted-foreground">{JSON.stringify(t.observation, null, 1)}</pre>
                  </div>
                ))}
                {!(s.scratchpad ?? []).length && <Empty>No tool calls yet.</Empty>}
              </CardContent>
            </Card>
          </TabsContent>

          <TabsContent value="policy" className="space-y-3">
            {s.policy && (
              <Card><CardContent className="space-y-2 pt-4 text-sm">
                <div>Route <Badge>{s.policy.route}</Badge> · priority <Badge variant="info">{s.policy.priority}</Badge> {s.policy.abstained && <Badge variant="warning">abstained</Badge>}</div>
                <ul className="text-xs">
                  {s.policy.rules.map((r: any) => (
                    <li key={r.id} className={r.fired ? "" : "text-muted-foreground line-through"}>{r.fired ? "●" : "○"} <b>{r.id}</b> {r.description} → {r.effect} {r.detail && <span className="text-muted-foreground">({r.detail})</span>}</li>
                  ))}
                </ul>
              </CardContent></Card>
            )}
            {(s.actions ?? []).map((a: any) => (
              <Card key={a.id}><CardContent className="space-y-2 pt-4 text-sm">
                <div className="flex items-center justify-between"><div><b>{a.id}</b> {a.type} <code className="text-xs">{JSON.stringify(a.params)}</code></div><StatusBadge status={a.status} /></div>
                <div className="text-xs text-muted-foreground">{a.justification}</div>
                <div className="grid gap-2 md:grid-cols-2">
                  {Object.entries<any>(a.judgments ?? {}).map(([k, j]) => (
                    <div key={k} className="text-xs"><div className="mb-0.5">{k}</div><ProbabilityBars probabilities={{ yes: j.p_yes, no: 1 - j.p_yes }} highlight={j.label} /></div>
                  ))}
                </div>
                <div className="text-xs">policy: <b>{a.policy?.outcome}</b> — {(a.policy?.triggered ?? []).map((r: any) => r.id).join(", ") || "no rules fired"}</div>
                {a.execution && <pre className="rounded bg-muted p-2 text-[11px]">{JSON.stringify(a.execution, null, 1)}</pre>}
              </CardContent></Card>
            ))}
            {!s.policy && !(s.actions ?? []).length && <Empty>No policy decision for this workflow yet.</Empty>}
          </TabsContent>

          <TabsContent value="memory" className="space-y-3">
            <Card><CardHeader><CardTitle className="text-sm">Recalled memories</CardTitle></CardHeader><CardContent className="space-y-1 text-xs">
              {(s.memories ?? []).map((m: any, i: number) => <div key={i}><Badge variant="secondary">{m.type}</Badge> {m.content} <span className="text-muted-foreground">({m.score})</span></div>)}
              {!(s.memories ?? []).length && <span className="text-muted-foreground">none</span>}
            </CardContent></Card>
            <Card><CardHeader><CardTitle className="text-sm">Memory consolidation</CardTitle></CardHeader><CardContent className="space-y-1 text-xs">
              {(s.memory_updates ?? []).map((m: any, i: number) => <div key={i}><Badge variant={m.action === "superseded" ? "warning" : "info"}>{m.action}</Badge> {m.content ?? m.reason}</div>)}
              {!(s.memory_updates ?? []).length && <span className="text-muted-foreground">Runs only store memories after verification.</span>}
            </CardContent></Card>
          </TabsContent>

          <TabsContent value="events">
            <Card><CardContent className="max-h-[600px] space-y-1 overflow-auto pt-4 font-mono text-[11px]">
              {events.map((e) => (
                <div key={e.id}><span className="text-muted-foreground">{new Date(e.at).toLocaleTimeString()}</span> <b>{e.type}</b> {JSON.stringify(e.payload).slice(0, 300)}</div>
              ))}
              {toolEvents.length === 0 && events.length === 0 && <span className="text-muted-foreground">waiting for events…</span>}
            </CardContent></Card>
          </TabsContent>
        </Tabs>
      </div>
    </div>
  );
}
