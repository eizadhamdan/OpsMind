import { useQuery } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { ModelPicker } from "@/components/ModelPicker";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { get, post } from "@/lib/api";

const EXAMPLES = [
  "Investigate why several billing-api requests started failing after the latest release. Identify similar historical incidents and prepare a resolution plan.",
  "What is the impact of the latest payments-gateway release? Which components changed and which past incidents involved them?",
  "Have we seen TLS certificate problems on api-gateway before, and how were they fixed?",
];

export default function InvestigatePage() {
  const nav = useNavigate();
  const [params] = useSearchParams();
  const { data: workflows = [] } = useQuery({ queryKey: ["workflows"], queryFn: () => get("/agents/workflows/") });
  const [workflow, setWorkflow] = useState(params.get("workflow") ?? "investigation");
  const [request, setRequest] = useState("");
  const [incident, setIncident] = useState(params.get("incident") ?? "");
  const [backend, setBackend] = useState("decision");
  const [models, setModels] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  const start = async () => {
    setBusy(true);
    setErr("");
    try {
      const run = await post("/agents/runs/", { workflow, request, incident_key: incident, judgment_backend: backend, models });
      nav(`/runs/${run.id}`);
    } catch (e: any) {
      setErr(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="max-w-5xl">
      <PageHeader title="Investigate" description="Start an agent workflow. Progress, judgments, evidence and approvals stream live." />
      <Card>
        <CardHeader><CardTitle className="text-sm">Task</CardTitle><CardDescription>Describe what you want investigated or pick an example.</CardDescription></CardHeader>
        <CardContent className="space-y-3">
          <Textarea rows={4} value={request} onChange={(e) => setRequest(e.target.value)} placeholder="Investigate why several devices started failing after release 2.4…" />
          <div className="flex flex-wrap gap-2">
            {EXAMPLES.map((ex) => <Button key={ex} size="sm" variant="outline" className="h-auto max-w-full whitespace-normal text-left leading-snug" onClick={() => setRequest(ex)}><Sparkles className="h-3 w-3 shrink-0" />{ex.slice(0, 48)}…</Button>)}
          </div>
          <div className="grid gap-3 md:grid-cols-3">
            <div className="space-y-1"><Label>Workflow</Label>
              <Select value={workflow} onChange={setWorkflow} options={workflows.map((w: any) => ({ value: w.key, label: w.key, hint: "" }))} />
              <div className="text-xs text-muted-foreground">{workflows.find((w: any) => w.key === workflow)?.description}</div>
            </div>
            <div className="space-y-1"><Label>Incident key (optional)</Label><Input value={incident} onChange={(e) => setIncident(e.target.value)} placeholder="INC-1003" /></div>
            <div className="space-y-1"><Label>Judgment backend</Label>
              <Select value={backend} onChange={setBackend} options={["decision", "llm", "open_weight", "classifier", "ensemble"].map((b) => ({ value: b, label: b }))} />
            </div>
          </div>
        </CardContent>
      </Card>
      <Card className="mt-4">
        <CardHeader><CardTitle className="text-sm">Models for this run</CardTitle><CardDescription>Defaults come from Settings; changes here apply to this run only.</CardDescription></CardHeader>
        <CardContent><ModelPicker value={models} onChange={setModels} roles={["planner", "reasoner", "fast", "decision", "open_weight"]} /></CardContent>
      </Card>
      {err && <div className="mt-3 text-sm text-red-600">{err}</div>}
      <Button className="mt-4" size="lg" disabled={busy || (!request && !incident)} onClick={start}>{busy ? "Starting…" : "Start run"}</Button>
    </div>
  );
}
