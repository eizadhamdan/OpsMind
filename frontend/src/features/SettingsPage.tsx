import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { useCatalog } from "@/components/ModelPicker";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get, post, put } from "@/lib/api";

export default function SettingsPage() {
  const qc = useQueryClient();
  const { data } = useCatalog();
  const { data: usage } = useQuery({ queryKey: ["usage"], queryFn: () => get("/models/usage/") });
  const { data: prompts = [] } = useQuery({ queryKey: ["prompts"], queryFn: () => get("/models/prompts/") });
  const [avail, setAvail] = useState<Record<string, boolean> | null>(null);
  const [saved, setSaved] = useState("");
  const save = async (role: string, model: string) => {
    await put("/models/preferences/", { [role]: model });
    setSaved(`${role} → ${model}`);
    qc.invalidateQueries({ queryKey: ["catalog"] });
  };
  return (
    <div className="space-y-4">
      <PageHeader title="Models & settings" description="Choose the Gemini model for each role. All options are free-tier models from config/models.yaml."
        actions={<Button variant="outline" onClick={async () => setAvail((await post("/models/refresh/")).availability)}>Check availability with my API key</Button>} />
      <Card>
        <CardHeader><CardTitle className="text-sm">Model roles</CardTitle><CardDescription>{saved && `saved: ${saved}`}</CardDescription></CardHeader>
        <CardContent className="grid gap-4 md:grid-cols-2">
          {data && Object.entries<any>(data.roles).map(([role, spec]) => (
            <div key={role} className="space-y-1 rounded-md border p-3">
              <div className="flex items-center justify-between"><b className="text-sm">{role}</b><Badge variant="secondary">{spec.kind}</Badge></div>
              <div className="text-xs text-muted-foreground">{spec.description}</div>
              <Select value={spec.effective} onChange={(v) => save(role, v)}
                options={spec.options.map((o: any) => ({ value: o.id, label: o.label, hint: avail ? (avail[o.id] ? "available" : "not visible") : o.free_tier ? "free" : "" }))} />
            </div>
          ))}
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle className="text-sm">Gateway usage</CardTitle><CardDescription>Cost is the would-be cost on the paid tier (free tier is $0). Circuit breakers: {JSON.stringify(data?.circuit_breakers ?? {})}</CardDescription></CardHeader>
        <CardContent>
          <Table><THead><TR><TH>Model</TH><TH>Kind</TH><TH>Calls</TH><TH>p50 / p95 ms</TH><TH>Tokens in / out</TH><TH>Errors</TH><TH>Cache hits</TH><TH>Would-cost $</TH></TR></THead><TBody>
            {(usage?.by_model ?? []).map((r: any, i: number) => (
              <TR key={i}><TD className="text-xs">{r.model_used}</TD><TD className="text-xs">{r.kind}</TD><TD>{r.calls}</TD><TD className="text-xs">{Math.round(r.p50_ms)} / {Math.round(r.p95_ms)}</TD>
                <TD className="text-xs">{r.input_tokens} / {r.output_tokens}</TD><TD>{r.errors}</TD><TD>{r.cache_hits}</TD><TD className="text-xs">{(r.cost_usd ?? 0).toFixed(5)}</TD></TR>
            ))}
          </TBody></Table>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle className="text-sm">Prompt registry (versioned)</CardTitle></CardHeader>
        <CardContent className="space-y-2">
          {prompts.map((p: any) => (
            <details key={p.name} className="rounded border p-2 text-xs"><summary className="cursor-pointer"><b>{p.name}</b> {p.version} <span className="text-muted-foreground">{p.sha256.slice(0, 10)}</span></summary>
              <pre className="mt-2 whitespace-pre-wrap">{p.template}</pre></details>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
