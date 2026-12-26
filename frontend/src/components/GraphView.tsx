import { forceCenter, forceCollide, forceLink, forceManyBody, forceSimulation } from "d3-force";
import { useEffect, useMemo, useState } from "react";

const COLORS: Record<string, string> = {
  Service: "#14b8a6", Component: "#6366f1", Team: "#f59e0b", Release: "#ec4899", Incident: "#ef4444", Customer: "#0ea5e9", Document: "#64748b",
};

type N = { id: string; label: string; x?: number; y?: number };
type L = { source: any; target: any; rel: string };

/** Lightweight force-directed knowledge-graph view (SVG + d3-force). */
export function GraphView({ data, onSelect, height = 560 }: { data: { nodes: any[]; edges: any[] }; onSelect?: (key: string) => void; height?: number }) {
  const [tick, setTick] = useState(0);
  const { nodes, links } = useMemo(() => {
    const nodes: N[] = (data?.nodes ?? []).map((n) => ({ id: n.key, label: n.label || n.key.split(":")[0] }));
    const ids = new Set(nodes.map((n) => n.id));
    const links: L[] = (data?.edges ?? []).filter((e) => ids.has(e.src) && ids.has(e.dst)).map((e) => ({ source: e.src, target: e.dst, rel: e.rel }));
    return { nodes, links };
  }, [data]);
  const width = 1000;
  useEffect(() => {
    const sim = forceSimulation(nodes as any)
      .force("link", forceLink(links as any).id((d: any) => d.id).distance(70))
      .force("charge", forceManyBody().strength(-220))
      .force("center", forceCenter(width / 2, height / 2))
      .force("collide", forceCollide(22))
      .on("tick", () => setTick((t) => t + 1));
    sim.alpha(1).restart();
    const stop = setTimeout(() => sim.stop(), 4000);
    return () => { sim.stop(); clearTimeout(stop); };
  }, [nodes, links, height]);

  return (
    <div className="overflow-hidden rounded-md border bg-card" data-tick={tick}>
      <svg viewBox={`0 0 ${width} ${height}`} className="h-full w-full">
        {links.map((l, i) => (
          <g key={i}>
            <line x1={l.source.x ?? 0} y1={l.source.y ?? 0} x2={l.target.x ?? 0} y2={l.target.y ?? 0} stroke="currentColor" strokeOpacity={0.2} />
            <text x={((l.source.x ?? 0) + (l.target.x ?? 0)) / 2} y={((l.source.y ?? 0) + (l.target.y ?? 0)) / 2} fontSize={7} fill="currentColor" opacity={0.45}>{l.rel}</text>
          </g>
        ))}
        {nodes.map((n) => (
          <g key={n.id} transform={`translate(${n.x ?? 0},${n.y ?? 0})`} className="cursor-pointer" onClick={() => onSelect?.(n.id)}>
            <circle r={9} fill={COLORS[n.label] ?? "#94a3b8"} stroke="white" strokeWidth={1.5} />
            <text x={12} y={4} fontSize={9} fill="currentColor">{n.id.split(":").slice(1).join(":")}</text>
          </g>
        ))}
      </svg>
      <div className="flex flex-wrap gap-3 border-t px-3 py-2 text-xs">
        {Object.entries(COLORS).map(([k, c]) => <span key={k} className="flex items-center gap-1"><span className="h-2.5 w-2.5 rounded-full" style={{ background: c }} />{k}</span>)}
      </div>
    </div>
  );
}
