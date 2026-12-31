import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { ModelPicker } from "@/components/ModelPicker";
import { JudgmentCard } from "@/components/Probability";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label, Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { get, post } from "@/lib/api";

const BACKENDS = ["decision", "llm", "open_weight", "classifier", "ensemble"];
const PALETTE: Record<string, string> = { decision: "hsl(var(--primary))", llm: "#6366f1", open_weight: "#f59e0b", classifier: "#ec4899", ensemble: "#0ea5e9" };

export default function JudgmentLabPage() {
  const { data: sets } = useQuery({ queryKey: ["qsets"], queryFn: () => get("/judgments/question-sets/") });
  const [input, setInput] = useState("After the latest firmware update several billing-api nodes stopped responding. Acme Corp cannot pay invoices and we see 503s.");
  const [qset, setQset] = useState("incident");
  const [backends, setBackends] = useState<string[]>(["decision", "llm"]);
  const [models, setModels] = useState<Record<string, string>>({});
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => { setBusy(true); setRes(await post("/judgments/evaluate/", { input, question_set: qset, backends, models }).finally(() => setBusy(false))); };
  const questions: string[] = res ? res.questions.map((q: any) => q.name) : [];
  const confData = questions.map((q) => ({ question: q, ...Object.fromEntries(backends.map((b) => [b, res?.results?.[b]?.judgments?.[q]?.confidence ?? null])) }));
  const latData = backends.map((b) => ({ backend: b, latency_ms: res?.results?.[b]?.latency_ms ?? 0 }));
  return (
    <div>
      <PageHeader title="Judgment lab" description="The same atomic questions on different judgment approaches: Gemini Decision models (calibrated probabilities), generative LLM JSON, open-weight Gemma with self-consistency, and a conventional classifier." />
      <Card className="mb-4"><CardContent className="space-y-3 pt-4">
        <Textarea rows={3} value={input} onChange={(e) => setInput(e.target.value)} />
        <div className="flex flex-wrap items-end gap-4">
          <div className="w-44 space-y-1"><Label>Question set</Label><Select value={qset} onChange={setQset} options={[{ value: "incident", label: "incident" }, { value: "ticket", label: "ticket" }]} /></div>
          {BACKENDS.map((b) => (
            <label key={b} className="flex items-center gap-1 text-sm"><input type="checkbox" checked={backends.includes(b)}
              onChange={(e) => setBackends(e.target.checked ? [...backends, b] : backends.filter((x) => x !== b))} />{b}</label>
          ))}
          <Button onClick={run} disabled={busy}>{busy ? "Evaluating…" : "Evaluate"}</Button>
        </div>
        <details><summary className="cursor-pointer text-xs text-muted-foreground">Models</summary><div className="mt-2"><ModelPicker value={models} onChange={setModels} roles={["decision", "fast", "open_weight"]} /></div></details>
        <div className="text-xs text-muted-foreground">Abstention threshold (selective prediction): confidence &lt; {sets?.min_confidence}</div>
      </CardContent></Card>
      {res && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <Card><CardHeader><CardTitle className="text-sm">Confidence by question & backend</CardTitle></CardHeader><CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%"><BarChart data={confData}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="question" fontSize={11} /><YAxis domain={[0, 1]} fontSize={11} /><Tooltip /><Legend />
                {backends.map((b) => <Bar key={b} dataKey={b} fill={PALETTE[b]} radius={[3, 3, 0, 0]} />)}</BarChart></ResponsiveContainer>
            </CardContent></Card>
            <Card><CardHeader><CardTitle className="text-sm">Latency (ms)</CardTitle></CardHeader><CardContent className="h-64">
              <ResponsiveContainer width="100%" height="100%"><BarChart data={latData}><CartesianGrid strokeDasharray="3 3" opacity={0.3} /><XAxis dataKey="backend" fontSize={11} /><YAxis fontSize={11} /><Tooltip />
                <Bar dataKey="latency_ms" fill="hsl(var(--primary))" radius={[3, 3, 0, 0]} /></BarChart></ResponsiveContainer>
            </CardContent></Card>
          </div>
          {backends.map((b) => (
            <Card key={b}>
              <CardHeader><CardTitle className="flex items-center gap-2 text-sm">{b}
                {res.results[b]?.error ? <Badge variant="danger">error</Badge> : <Badge variant="secondary">{res.results[b]?.model} · {res.results[b]?.calls} call(s) · {res.results[b]?.input_tokens} in / {res.results[b]?.output_tokens} out tokens</Badge>}
              </CardTitle></CardHeader>
              <CardContent>
                {res.results[b]?.error ? <div className="text-sm text-red-600">{res.results[b].error}</div> : (
                  <div className="grid gap-3 md:grid-cols-2">
                    {Object.entries<any>(res.results[b]?.judgments ?? {}).map(([k, j]) => <JudgmentCard key={k} name={k} j={j} threshold={sets?.min_confidence} />)}
                  </div>
                )}
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
