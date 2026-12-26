import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Label } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { get, post } from "@/lib/api";

function Slider({ label, value, onChange }: { label: string; value: number; onChange: (v: number) => void }) {
  return (
    <div className="space-y-1"><Label>{label}: {value.toFixed(2)}</Label>
      <input type="range" min={0} max={1} step={0.01} value={value} onChange={(e) => onChange(Number(e.target.value))} className="w-full accent-teal-600" /></div>
  );
}

export default function PoliciesPage() {
  const { data: cfg } = useQuery({ queryKey: ["policy-config"], queryFn: () => get("/policies/config/") });
  const [pOut, setPOut] = useState(0.9); const [conf, setConf] = useState(0.8); const [pSec, setPSec] = useState(0.1); const [urg, setUrg] = useState(4);
  const [prod, setProd] = useState(true); const [secCrit, setSecCrit] = useState(false); const [breach, setBreach] = useState(false); const [tier, setTier] = useState("1");
  const [action, setAction] = useState("run_runbook"); const [runbook, setRunbook] = useState("restart-service"); const [role, setRole] = useState("agent");
  const [aj, setAj] = useState({ suitable: 0.9, evidence_supports: 0.8, risky: 0.2, injection_suspected: 0.05 });
  const [route, setRoute] = useState<any>(null); const [act, setAct] = useState<any>(null);
  const simulate = async () => {
    setRoute(await post("/policies/simulate/", { kind: "incident", judgments: { is_outage: { p_yes: pOut, confidence: conf }, security_issue: { p_yes: pSec, confidence: 0.9 }, urgency: { value: urg } },
      service: { is_production: prod, is_security_critical: secCrit, tier: Number(tier) }, sla: { breached: breach } }));
    setAct(await post("/policies/simulate/", { kind: "action", action: { type: action, params: { runbook } },
      judgments: Object.fromEntries(Object.entries(aj).map(([k, v]) => [k, { p_yes: v }])), context: { role, service_tier: Number(tier), incident_exists: true } }));
  };
  const Rules = ({ d }: { d: any }) => (
    <ul className="space-y-0.5 text-xs">{d.rules.map((r: any) => <li key={r.id} className={r.fired ? "" : "text-muted-foreground"}>{r.fired ? "●" : "○"} <b>{r.id}</b> {r.description} → <i>{r.effect}</i> {r.detail}</li>)}</ul>
  );
  return (
    <div>
      <PageHeader title="Policy simulator" description="Deterministic rules combine model judgments with facts. Move the sliders to see which rule decides." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card><CardHeader><CardTitle className="text-sm">Incident routing inputs</CardTitle></CardHeader><CardContent className="space-y-3">
          <Slider label="P(outage)" value={pOut} onChange={setPOut} />
          <Slider label="confidence (is_outage)" value={conf} onChange={setConf} />
          <Slider label="P(security issue)" value={pSec} onChange={setPSec} />
          <div className="space-y-1"><Label>urgency: {urg}</Label><input type="range" min={1} max={5} step={0.1} value={urg} onChange={(e) => setUrg(Number(e.target.value))} className="w-full accent-teal-600" /></div>
          <div className="flex flex-wrap gap-4 text-sm">
            <label><input type="checkbox" checked={prod} onChange={(e) => setProd(e.target.checked)} /> production</label>
            <label><input type="checkbox" checked={secCrit} onChange={(e) => setSecCrit(e.target.checked)} /> security-critical service</label>
            <label><input type="checkbox" checked={breach} onChange={(e) => setBreach(e.target.checked)} /> SLA breached</label>
          </div>
          <div className="w-32 space-y-1"><Label>Service tier</Label><Select value={tier} onChange={setTier} options={["1", "2", "3"].map((t) => ({ value: t, label: t }))} /></div>
        </CardContent></Card>
        <Card><CardHeader><CardTitle className="text-sm">Action inputs</CardTitle></CardHeader><CardContent className="space-y-3">
          <div className="grid grid-cols-3 gap-2">
            <div className="space-y-1"><Label>Action</Label><Select value={action} onChange={setAction} options={Object.keys(cfg?.actions ?? {}).concat(["delete_database"]).map((a) => ({ value: a, label: a }))} /></div>
            <div className="space-y-1"><Label>Runbook</Label><Select value={runbook} onChange={setRunbook} options={(cfg?.runbook_allowlist ?? []).concat(["drop-database"]).map((a: string) => ({ value: a, label: a }))} /></div>
            <div className="space-y-1"><Label>Role</Label><Select value={role} onChange={setRole} options={["agent", "engineer", "admin"].map((a) => ({ value: a, label: a }))} /></div>
          </div>
          {Object.entries(aj).map(([k, v]) => <Slider key={k} label={`P(${k})`} value={v} onChange={(x) => setAj({ ...aj, [k]: x })} />)}
        </CardContent></Card>
      </div>
      <Button className="my-4" onClick={simulate}>Evaluate policy</Button>
      <div className="grid gap-4 lg:grid-cols-2">
        {route && <Card><CardHeader><CardTitle className="text-sm">Route: <Badge>{route.route}</Badge> <Badge variant="info">{route.priority}</Badge></CardTitle></CardHeader><CardContent><Rules d={route} /></CardContent></Card>}
        {act && <Card><CardHeader><CardTitle className="text-sm">Action outcome: <Badge variant={act.outcome === "allowed" ? "success" : act.outcome === "denied" ? "danger" : "warning"}>{act.outcome}</Badge></CardTitle></CardHeader><CardContent><Rules d={act} /></CardContent></Card>}
      </div>
    </div>
  );
}
