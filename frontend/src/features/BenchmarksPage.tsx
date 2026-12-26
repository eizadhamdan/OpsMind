import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { ChartSpec, DataTable } from "@/components/Charts";
import { StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { Empty, PageHeader, Progress } from "@/components/ui/misc";
import { get, post } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

export default function BenchmarksPage() {
  const { data: suites = [] } = useQuery({ queryKey: ["suites"], queryFn: () => get("/evaluation/suites/") });
  const { data: runs = [], refetch } = useQuery({ queryKey: ["bench-runs"], queryFn: () => get("/evaluation/runs/"), refetchInterval: 3000 });
  const [params, setParams] = useState<Record<string, string>>({});
  const [selected, setSelected] = useState<string>();
  const sel = runs.find((r: any) => r.id === selected) ?? runs.find((r: any) => r.status === "succeeded");
  const [err, setErr] = useState("");
  const start = async (suite: string, defaults: any) => {
    let p = defaults;
    try { p = params[suite] ? JSON.parse(params[suite]) : defaults; setErr(""); } catch { setErr(`Invalid JSON for ${suite}`); return; }
    const r = await post("/evaluation/runs/", { suite, params: p });
    setSelected(r.id);
    refetch();
  };
  return (
    <div className="space-y-4">
      <PageHeader title="Benchmarks" description="Research questions with measurable outcomes. Free-tier quotas are small: keep limits low and increase gradually." />
      {err && <div className="text-sm text-red-600">{err}</div>}
      <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
        {suites.map((s: any) => (
          <Card key={s.key}>
            <CardHeader><CardTitle className="text-sm">{s.key}</CardTitle></CardHeader>
            <CardContent className="space-y-2">
              <p className="text-xs text-muted-foreground">{s.description}</p>
              <Textarea rows={3} className="font-mono text-[11px]" value={params[s.key] ?? JSON.stringify(s.defaults)} onChange={(e) => setParams({ ...params, [s.key]: e.target.value })} />
              <Button size="sm" onClick={() => start(s.key, s.defaults)}>Run</Button>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
        <Card><CardHeader><CardTitle className="text-sm">History</CardTitle></CardHeader><CardContent className="space-y-1">
          {runs.map((r: any) => (
            <button key={r.id} onClick={() => setSelected(r.id)} className={`w-full rounded px-2 py-1.5 text-left text-xs ${sel?.id === r.id ? "bg-primary/10" : "hover:bg-muted"}`}>
              <div className="flex justify-between"><b>{r.suite}</b><StatusBadge status={r.status} /></div>
              <div className="text-muted-foreground">{fmtDate(r.created_at)}</div>
              {r.status === "running" && <><Progress value={r.progress} className="mt-1" /><div className="truncate">{r.message}</div></>}
            </button>
          ))}
        </CardContent></Card>
        <div className="space-y-4">
          {!sel ? <Empty>Run a suite to see results.</Empty> : sel.status !== "succeeded" ? (
            <Card><CardContent className="pt-4 text-sm"><StatusBadge status={sel.status} /> {sel.message}</CardContent></Card>
          ) : (
            <>
              <Card><CardHeader><CardTitle className="text-sm">{sel.suite} · headline metrics</CardTitle></CardHeader>
                <CardContent><pre className="text-xs">{JSON.stringify(sel.results.metrics, null, 2)}</pre>
                  {(sel.results.notes ?? []).map((n: string, i: number) => <p key={i} className="mt-2 text-xs text-muted-foreground">{n}</p>)}</CardContent></Card>
              <div className="grid gap-4 xl:grid-cols-2">{(sel.results.charts ?? []).map((c: any, i: number) => <ChartSpec key={i} spec={c} />)}</div>
              {(sel.results.tables ?? []).map((t: any, i: number) => <DataTable key={i} {...t} />)}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
