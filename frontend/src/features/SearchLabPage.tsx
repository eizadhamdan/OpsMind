import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { EvidenceCard } from "@/components/Evidence";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { Empty, PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { get, post } from "@/lib/api";

export default function SearchLabPage() {
  const { data: info } = useQuery({ queryKey: ["retrievers"], queryFn: () => get("/knowledge/retrievers/") });
  const [query, setQuery] = useState("Which downstream services does billing-api call at runtime?");
  const [enabled, setEnabled] = useState<Record<string, boolean>>({});
  const [rerank, setRerank] = useState("none");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const available = Object.entries<boolean>(info?.retrievers ?? {});
  const run = async () => {
    setBusy(true);
    const retrievers = available.filter(([n, ok]) => ok && (enabled[n] ?? true)).map(([n]) => n);
    setRes(await post("/knowledge/search/", { query, retrievers, rerank, k: 8 }).finally(() => setBusy(false)));
  };
  return (
    <div>
      <PageHeader title="Retrieval lab" description="Compare BM25, dense, ColBERT, Gemini visual and ColPali retrieval, fused with Reciprocal Rank Fusion, optionally reranked." />
      <Card className="mb-4"><CardContent className="space-y-3 pt-4">
        <Input value={query} onChange={(e) => setQuery(e.target.value)} onKeyDown={(e) => e.key === "Enter" && run()} />
        <div className="flex flex-wrap items-end gap-4">
          {available.map(([n, ok]) => (
            <label key={n} className={`flex items-center gap-1 text-sm ${ok ? "" : "opacity-40"}`}>
              <input type="checkbox" disabled={!ok} checked={ok && (enabled[n] ?? true)} onChange={(e) => setEnabled({ ...enabled, [n]: e.target.checked })} /> {n}
            </label>
          ))}
          <div className="w-48 space-y-1"><Label>Reranker</Label><Select value={rerank} onChange={setRerank} options={(info?.rerankers ?? ["none"]).map((r: string) => ({ value: r, label: r }))} /></div>
          <Button onClick={run} disabled={busy}>{busy ? "Searching…" : "Search"}</Button>
        </div>
      </CardContent></Card>
      {!res ? <Empty>Run a query to see fused evidence and per-retriever rankings.</Empty> : (
        <div className="grid gap-4 lg:grid-cols-[1fr_320px]">
          <div className="space-y-3">{res.evidence.map((e: any) => <EvidenceCard key={e.id} e={e} />)}</div>
          <div className="space-y-3">
            <Card><CardHeader><CardTitle className="text-sm">Timings (ms)</CardTitle></CardHeader><CardContent className="space-y-1 text-xs">
              {Object.entries<number>(res.timings_ms).map(([k, v]) => <div key={k} className="flex justify-between"><span>{k}</span><span>{v}</span></div>)}
            </CardContent></Card>
            <Card><CardHeader><CardTitle className="text-sm">Per-retriever top pages</CardTitle></CardHeader><CardContent className="space-y-2 text-xs">
              {Object.entries<any[]>(res.per_retriever).map(([k, v]) => (
                <div key={k}><Badge variant="secondary">{k}</Badge> <span className="text-muted-foreground">{v.map((x) => x.page_id).join(", ") || "no hits"}</span></div>
              ))}
            </CardContent></Card>
          </div>
        </div>
      )}
    </div>
  );
}
