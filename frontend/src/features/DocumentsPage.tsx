import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Upload } from "lucide-react";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";

import { PageImage } from "@/components/Evidence";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input, Label } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { Select } from "@/components/ui/select";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { api, get, post, rows } from "@/lib/api";
import { fmtDate } from "@/lib/utils";

const DOC_TYPES = ["manual", "runbook", "architecture", "release_notes", "incident_report", "research", "scanned_memo"];

export function DocumentsPage() {
  const qc = useQueryClient();
  const [q, setQ] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [docType, setDocType] = useState("manual");
  const [msg, setMsg] = useState("");
  const { data } = useQuery({ queryKey: ["documents", q], queryFn: () => get(`/knowledge/documents/?limit=200&q=${encodeURIComponent(q)}`), refetchInterval: 5000 });
  const upload = async () => {
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    fd.append("doc_type", docType);
    const res = await api("/knowledge/upload/", { method: "POST", body: fd });
    setMsg(res.detail ?? `queued version ${res.version_id}`);
    qc.invalidateQueries({ queryKey: ["documents"] });
  };
  return (
    <div>
      <PageHeader title="Documents" description="Content-addressed, versioned documents. New content under the same title becomes a new version; only current versions are searchable." />
      <Card className="mb-4">
        <CardContent className="flex flex-wrap items-end gap-3 pt-4">
          <div className="space-y-1"><Label>File (PDF, Markdown, CSV, image)</Label><Input type="file" onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>
          <div className="w-48 space-y-1"><Label>Type</Label><Select value={docType} onChange={setDocType} options={DOC_TYPES.map((t) => ({ value: t, label: t }))} /></div>
          <Button onClick={upload} disabled={!file}><Upload className="h-4 w-4" />Upload & ingest</Button>
          {msg && <span className="text-sm text-muted-foreground">{msg}</span>}
        </CardContent>
      </Card>
      <Input placeholder="filter by title…" value={q} onChange={(e) => setQ(e.target.value)} className="mb-3 max-w-xs" />
      <Card><CardContent className="pt-4">
        <Table>
          <THead><TR><TH>Title</TH><TH>Type</TH><TH>Source</TH><TH>Version</TH><TH>Pages</TH><TH>Status</TH><TH>Index time</TH></TR></THead>
          <TBody>
            {rows(data).map((d: any) => (
              <TR key={d.id}>
                <TD><Link className="text-primary" to={`/documents/${d.id}`}>{d.title}</Link></TD>
                <TD><Badge variant="secondary">{d.doc_type}</Badge></TD>
                <TD className="text-xs">{d.source_type}</TD>
                <TD className="text-xs">v{d.current_version?.version ?? "–"} / {d.versions_count}</TD>
                <TD className="text-xs">{d.current_version?.page_count ?? "–"}</TD>
                <TD><StatusBadge status={d.current_version?.status ?? "pending"} /></TD>
                <TD className="text-xs text-muted-foreground">{d.current_version?.index_stats?.total_ms ? `${(d.current_version.index_stats.total_ms / 1000).toFixed(1)} s` : "–"}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </CardContent></Card>
    </div>
  );
}

export function DocumentDetailPage() {
  const { id } = useParams();
  const [version, setVersion] = useState<string | undefined>();
  const { data: doc } = useQuery({ queryKey: ["document", id], queryFn: () => get(`/knowledge/documents/${id}/`) });
  const { data: versions = [] } = useQuery({ queryKey: ["versions", id], queryFn: () => get(`/knowledge/documents/${id}/versions/`) });
  const { data: pages = [] } = useQuery({ queryKey: ["pages", id, version], queryFn: () => get(`/knowledge/documents/${id}/pages/${version ? `?version=${version}` : ""}`) });
  const [sel, setSel] = useState(0);
  if (!doc) return null;
  const page = pages[sel];
  return (
    <div>
      <PageHeader title={doc.title} description={`${doc.doc_type} · ${doc.source_type}`}
        actions={<Button variant="outline" onClick={() => post(`/knowledge/documents/${id}/reingest/`)}>Re-ingest</Button>} />
      <div className="mb-3 flex flex-wrap gap-2">
        {versions.map((v: any) => (
          <Button key={v.id} size="sm" variant={(version ?? doc.current_version?.id) === v.id ? "default" : "outline"} onClick={() => { setVersion(v.id); setSel(0); }}>
            v{v.version} {v.is_current && "(current)"} · {v.status}
          </Button>
        ))}
      </div>
      <div className="grid gap-4 lg:grid-cols-[180px_1fr_1fr]">
        <Card><CardContent className="max-h-[75vh] space-y-1 overflow-auto pt-4">
          {pages.map((p: any, i: number) => (
            <button key={p.id} onClick={() => setSel(i)} className={`block w-full rounded px-2 py-1 text-left text-xs ${i === sel ? "bg-primary/10 text-primary" : "hover:bg-muted"}`}>
              page {p.number} <Badge variant="outline" className="ml-1">{p.complexity}</Badge>
            </button>
          ))}
        </CardContent></Card>
        <Card><CardContent className="pt-4">{page && <PageImage imageKey={page.image_key} />}</CardContent></Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Extracted content</CardTitle></CardHeader>
          <CardContent className="max-h-[75vh] space-y-3 overflow-auto text-xs">
            {page?.text && <div><b>Text layer</b><pre className="whitespace-pre-wrap">{page.text}</pre></div>}
            {page?.ocr_text && <div><b>OCR (Gemini vision)</b><pre className="whitespace-pre-wrap">{page.ocr_text}</pre></div>}
            {page?.caption && <div><b>Diagram/table description (Gemini vision)</b><p>{page.caption}</p></div>}
            {doc.current_version?.index_stats && <div><b>Index stats</b><pre>{JSON.stringify(doc.current_version.index_stats, null, 1)}</pre></div>}
            <div className="text-muted-foreground">created {fmtDate(doc.created_at)}</div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
