import { FileText } from "lucide-react";
import { useState } from "react";

import { Badge } from "@/components/ui/badge";
import { fileUrl } from "@/lib/api";

/** Shows the actual retrieved PDF page image with highlight boxes over the matched text. */
export function PageImage({ imageKey, highlights }: { imageKey?: string; highlights?: number[][] }) {
  if (!imageKey) return <div className="flex h-40 items-center justify-center rounded border bg-muted text-xs text-muted-foreground">no page image</div>;
  return (
    <div className="relative inline-block w-full">
      <img src={fileUrl(imageKey)} className="w-full rounded border" loading="lazy" />
      {(highlights ?? []).map((b, i) => (
        <div key={i} className="pointer-events-none absolute rounded-sm border border-amber-500 bg-amber-300/30"
          style={{ left: `${b[0] * 100}%`, top: `${b[1] * 100}%`, width: `${(b[2] - b[0]) * 100}%`, height: `${(b[3] - b[1]) * 100}%` }} />
      ))}
    </div>
  );
}

export function EvidenceCard({ e }: { e: any }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-md border p-3">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="flex items-center gap-2 text-sm font-medium">
            <Badge variant="info">{e.id}</Badge>
            <FileText className="h-4 w-4 shrink-0 text-muted-foreground" />
            <span className="truncate">{e.document_title}</span>
          </div>
          <div className="mt-1 flex flex-wrap gap-1 text-xs text-muted-foreground">
            <span>page {e.page_number}</span>·<span>v{e.version}</span>·<Badge variant="outline">{e.complexity}</Badge>
            {Object.keys(e.retrievers ?? {}).map((r) => <Badge key={r} variant="secondary">{r}</Badge>)}
          </div>
        </div>
        <button className="text-xs text-primary hover:underline" onClick={() => setOpen(!open)}>{open ? "hide page" : "show page"}</button>
      </div>
      <p className="mt-2 line-clamp-4 whitespace-pre-wrap text-xs text-muted-foreground">{e.text}</p>
      {open && <div className="mt-2"><PageImage imageKey={e.image_key} highlights={e.highlights} /></div>}
    </div>
  );
}
