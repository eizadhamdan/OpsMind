import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { JobWatcher } from "@/components/JobWatcher";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label, Textarea } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { del, get, post, rows } from "@/lib/api";
import { fmtDate, pct } from "@/lib/utils";

const TYPES = ["all", "semantic", "episodic", "procedural", "temporal"];

export default function MemoryPage() {
  const qc = useQueryClient();
  const [type, setType] = useState("all");
  const [status, setStatus] = useState("active");
  const [query, setQuery] = useState("");
  const [asOf, setAsOf] = useState("");
  const [recall, setRecall] = useState<any>(null);
  const [job, setJob] = useState<string>();
  const [history, setHistory] = useState<any>(null);
  const [newMem, setNewMem] = useState({ type: "semantic", content: "", subject: "", predicate: "", object: "" });
  const { data } = useQuery({ queryKey: ["memories", type, status], queryFn: () => get(`/memory/items/?limit=200${type !== "all" ? `&type=${type}` : ""}${status !== "all" ? `&status=${status}` : ""}`) });
  const { data: events = [] } = useQuery({ queryKey: ["memory-events"], queryFn: () => get("/memory/events/") });

  const maintenance = async (action: string) => setJob((await post("/memory/maintenance/", { action })).job_id);
  const add = async () => { await post("/memory/items/", { ...newMem }); qc.invalidateQueries({ queryKey: ["memories"] }); };
  return (
    <div className="space-y-4">
      <PageHeader title="Persistent memory" description="Semantic, episodic, procedural and temporal memory with dedup, contradiction detection, versioning, expiry, provenance — plus a MeMo-inspired parametric memory."
        actions={<>
          <Button variant="outline" onClick={() => maintenance("consolidate")}>Consolidate</Button>
          <Button variant="outline" onClick={() => maintenance("expire")}>Expire</Button>
          <Button onClick={() => maintenance("train_memo")}>Train MeMo model</Button>
        </>} />
      <JobWatcher jobId={job} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-sm">Recall (relevance × recency × importance)</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <div className="flex gap-2">
              <Input placeholder="ask memory…" value={query} onChange={(e) => setQuery(e.target.value)} />
              <Input type="date" className="w-44" value={asOf} onChange={(e) => setAsOf(e.target.value)} title="as-of date (temporal query)" />
              <Button onClick={async () => setRecall(await post("/memory/recall/", { query, as_of: asOf ? `${asOf}T00:00:00Z` : undefined }))}>Recall</Button>
            </div>
            {recall && (
              <div className="grid gap-3 md:grid-cols-2">
                <div><div className="mb-1 text-xs font-semibold">Structured memory</div>
                  {recall.structured.map((m: any) => (
                    <div key={m.id} className="mb-1 rounded border p-2 text-xs"><Badge variant="secondary">{m.type}</Badge> {m.content}
                      <div className="text-muted-foreground">score {m.score} · rel {m.relevance} · rec {m.recency} · v{m.version}</div></div>
                  ))}</div>
                <div><div className="mb-1 text-xs font-semibold">MeMo parametric memory</div>
                  {recall.memo.length === 0 && <div className="text-xs text-muted-foreground">Train the MeMo model first.</div>}
                  {recall.memo.map((m: any) => <div key={m.id} className="mb-1 rounded border p-2 text-xs">{m.content}<div className="text-muted-foreground">p = {pct(m.p, 1)}</div></div>)}</div>
              </div>
            )}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Add memory manually (goes through the full lifecycle)</CardTitle></CardHeader>
          <CardContent className="space-y-2">
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1"><Label>Type</Label><Select value={newMem.type} onChange={(v) => setNewMem({ ...newMem, type: v })} options={TYPES.slice(1).map((t) => ({ value: t, label: t }))} /></div>
              <div className="space-y-1"><Label>Subject</Label><Input value={newMem.subject} onChange={(e) => setNewMem({ ...newMem, subject: e.target.value })} /></div>
              <div className="space-y-1"><Label>Predicate</Label><Input value={newMem.predicate} onChange={(e) => setNewMem({ ...newMem, predicate: e.target.value })} /></div>
              <div className="space-y-1"><Label>Object</Label><Input value={newMem.object} onChange={(e) => setNewMem({ ...newMem, object: e.target.value })} /></div>
            </div>
            <Textarea placeholder="content" value={newMem.content} onChange={(e) => setNewMem({ ...newMem, content: e.target.value })} />
            <Button onClick={add} disabled={!newMem.content}>Add</Button>
          </CardContent>
        </Card>
      </div>
      <div className="flex gap-2">
        <Select className="w-44" value={type} onChange={setType} options={TYPES.map((t) => ({ value: t, label: t }))} />
        <Select className="w-44" value={status} onChange={setStatus} options={["all", "active", "superseded", "consolidated", "expired", "deleted"].map((t) => ({ value: t, label: t }))} />
      </div>
      <div className="grid gap-4 lg:grid-cols-[1fr_380px]">
        <Card><CardContent className="pt-4">
          <Table>
            <THead><TR><TH>Type</TH><TH>Content</TH><TH>Valid</TH><TH>v</TH><TH>Status</TH><TH /></TR></THead>
            <TBody>
              {rows(data).map((m: any) => (
                <TR key={m.id}>
                  <TD><Badge variant="secondary">{m.mem_type}</Badge></TD>
                  <TD className="max-w-lg text-xs">{m.content}</TD>
                  <TD className="text-[11px] text-muted-foreground">{m.valid_from?.slice(0, 10) ?? "–"} → {m.valid_to?.slice(0, 10) ?? "now"}</TD>
                  <TD className="text-xs">{m.version}</TD>
                  <TD><StatusBadge status={m.status} /></TD>
                  <TD className="space-x-1 whitespace-nowrap">
                    <Button size="sm" variant="ghost" onClick={async () => setHistory(await get(`/memory/items/${m.id}/history/`))}>history</Button>
                    <Button size="sm" variant="ghost" onClick={async () => { await del(`/memory/items/${m.id}/`); qc.invalidateQueries({ queryKey: ["memories"] }); }}>delete</Button>
                  </TD>
                </TR>
              ))}
            </TBody>
          </Table>
        </CardContent></Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">{history ? "Version history & provenance" : "Lifecycle events"}</CardTitle></CardHeader>
          <CardContent className="max-h-[560px] space-y-1 overflow-auto text-xs">
            {history ? (
              <>
                {history.versions.map((v: any) => <div key={v.id} className="rounded border p-2"><b>v{v.version}</b> <StatusBadge status={v.status} /> {v.content}<pre className="text-[10px] text-muted-foreground">{JSON.stringify(v.provenance, null, 1)}</pre></div>)}
                <Button size="sm" variant="ghost" onClick={() => setHistory(null)}>back to events</Button>
              </>
            ) : events.map((e: any) => <div key={e.id}><span className="text-muted-foreground">{fmtDate(e.created_at)}</span> <b>{e.event}</b> {JSON.stringify(e.details).slice(0, 120)}</div>)}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
