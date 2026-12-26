import { Badge } from "@/components/ui/badge";
import { cn, pct } from "@/lib/utils";

/** Horizontal probability bars for a single judgment's distribution. */
export function ProbabilityBars({ probabilities, highlight, max = 8 }: { probabilities: Record<string, number>; highlight?: string; max?: number }) {
  const entries = Object.entries(probabilities ?? {}).sort((a, b) => b[1] - a[1]).slice(0, max);
  return (
    <div className="space-y-1">
      {entries.map(([k, v]) => (
        <div key={k} className="flex items-center gap-2 text-xs">
          <div className="w-40 truncate text-muted-foreground" title={k}>{k}</div>
          <div className="h-2.5 flex-1 overflow-hidden rounded bg-muted">
            <div className={cn("h-full rounded", k === highlight ? "bg-primary" : "bg-indigo-400/60")} style={{ width: `${v * 100}%` }} />
          </div>
          <div className="w-12 text-right tabular-nums">{pct(v, 1)}</div>
        </div>
      ))}
    </div>
  );
}

/** Confidence gauge with the abstention threshold marked. */
export function ConfidenceMeter({ value, threshold }: { value: number; threshold?: number }) {
  return (
    <div className="relative h-2 w-full rounded bg-muted">
      <div className={cn("h-full rounded", threshold !== undefined && value < threshold ? "bg-amber-500" : "bg-emerald-500")}
        style={{ width: `${value * 100}%` }} />
      {threshold !== undefined && <div className="absolute top-[-3px] h-3.5 w-0.5 bg-foreground/60" style={{ left: `${threshold * 100}%` }} title={`abstain below ${threshold}`} />}
    </div>
  );
}

export function JudgmentCard({ name, j, threshold }: { name: string; j: any; threshold?: number }) {
  const abstain = threshold !== undefined && (j?.confidence ?? 0) < threshold;
  const value = j?.type === "noul" ? `P(yes) = ${pct(j.p_yes ?? j.value, 1)}` : j?.type === "score" ? `E[score] = ${Number(j.value ?? 0).toFixed(2)}` : String(j?.value);
  return (
    <div className="rounded-md border p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <div className="text-sm font-medium">{name}</div>
        <div className="flex items-center gap-1">
          <Badge variant="secondary">{j?.type}</Badge>
          {abstain ? <Badge variant="warning">abstain</Badge> : <Badge variant="success">{j?.label}</Badge>}
        </div>
      </div>
      <div className="mb-2 text-xs text-muted-foreground">{value}</div>
      <ProbabilityBars probabilities={j?.probabilities ?? {}} highlight={j?.label} />
      <div className="mt-2 flex items-center gap-2 text-xs">
        <span className="w-20 text-muted-foreground">confidence</span>
        <ConfidenceMeter value={j?.confidence ?? 0} threshold={threshold} />
        <span className="w-12 text-right tabular-nums">{pct(j?.confidence, 0)}</span>
      </div>
    </div>
  );
}

export function JudgmentGrid({ judgments, threshold }: { judgments: Record<string, any>; threshold?: number }) {
  return (
    <div className="grid gap-3 md:grid-cols-2">
      {Object.entries(judgments ?? {}).map(([k, v]) => <JudgmentCard key={k} name={k} j={v} threshold={threshold} />)}
    </div>
  );
}
