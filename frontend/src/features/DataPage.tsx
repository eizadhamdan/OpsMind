import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { JobWatcher } from "@/components/JobWatcher";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get, post } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

export default function DataPage() {
  const { data: batches = [], refetch } = useQuery({ queryKey: ["batches"], queryFn: () => get("/ops/batches/") });
  const { data: jobs } = useQuery({ queryKey: ["jobs"], queryFn: () => get("/jobs/?limit=10"), refetchInterval: 3000 });
  const [form, setForm] = useState({ batch: `batch-${String(batches.length + 1).padStart(3, "0")}`, incidents: 40, tickets: 60, days: 45, seed: 7, enrich: 0 });
  const [job, setJob] = useState<string>();
  const [err, setErr] = useState("");
  const generate = async () => {
    setErr("");
    try { setJob((await post("/ops/generate/", { ...form, with_documents: true, ingest: true })).job_id); refetch(); } catch (e: any) { setErr(e.message); }
  };
  const num = (k: keyof typeof form) => (e: React.ChangeEvent<HTMLInputElement>) => setForm({ ...form, [k]: k === "batch" ? e.target.value : Number(e.target.value) });
  return (
    <div className="space-y-4">
      <PageHeader title="Data" description="Append-only data management: every manual run adds a new batch; existing data is never deleted." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-sm">Generate a synthetic batch</CardTitle>
            <CardDescription>Incidents, tickets, releases, telemetry, logs and PDFs (architecture diagrams, runbooks, release notes tables, scanned memos, postmortems). Keys and versions continue from existing data.</CardDescription></CardHeader>
          <CardContent className="space-y-3">
            <div className="grid grid-cols-3 gap-2">
              {(["batch", "incidents", "tickets", "days", "seed", "enrich"] as const).map((k) => (
                <div key={k} className="space-y-1"><Label>{k}{k === "enrich" && " (Gemini rewrites)"}</Label><Input value={form[k]} onChange={num(k)} /></div>
              ))}
            </div>
            {err && <div className="text-sm text-red-600">{err}</div>}
            <Button onClick={generate}>Generate & ingest</Button>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Public sources</CardTitle>
            <CardDescription>Downloads the sources in config/public_sources.yaml (AWS SaaS whitepaper, reference architecture README, public postmortem list). Duplicates are skipped.</CardDescription></CardHeader>
          <CardContent><Button variant="outline" onClick={async () => setJob((await post("/ops/public-sources/fetch/", { ingest: true })).job_id)}>Fetch & ingest public sources</Button></CardContent>
        </Card>
      </div>
      <JobWatcher jobId={job} />
      <Card>
        <CardHeader><CardTitle className="text-sm">Batches</CardTitle></CardHeader>
        <CardContent>
          <Table><THead><TR><TH>Name</TH><TH>Kind</TH><TH>Counts</TH><TH>Created</TH></TR></THead><TBody>
            {batches.map((b: any) => <TR key={b.name}><TD>{b.name}</TD><TD>{b.kind}</TD><TD className="text-xs">{JSON.stringify(b.counts)}</TD><TD className="text-xs">{fmtDate(b.created_at)}</TD></TR>)}
          </TBody></Table>
        </CardContent>
      </Card>
      <Card>
        <CardHeader><CardTitle className="text-sm">Recent jobs</CardTitle></CardHeader>
        <CardContent className="space-y-2">{(jobs?.results ?? []).map((j: any) => <div key={j.id} className="text-xs"><b>{j.kind}</b> {j.status} · {j.message}</div>)}</CardContent>
      </Card>
    </div>
  );
}
