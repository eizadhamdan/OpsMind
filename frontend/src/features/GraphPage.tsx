import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { GraphView } from "@/components/GraphView";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { PageHeader } from "@/components/ui/misc";
import { get, post } from "@/lib/api";

export default function GraphPage() {
  const [key, setKey] = useState("");
  const [focus, setFocus] = useState("");
  const [depth, setDepth] = useState(1);
  const { data, refetch } = useQuery({
    queryKey: ["graph", focus, depth],
    queryFn: () => get(focus ? `/knowledge/graph/?key=${encodeURIComponent(focus)}&depth=${depth}` : "/knowledge/graph/?labels=Service,Team,Component"),
  });
  return (
    <div>
      <PageHeader title="Knowledge graph" description="Derived from PostgreSQL (source of truth) into Neo4j: services, components, releases, incidents, customers, documents."
        actions={<Button variant="outline" onClick={async () => { await post("/knowledge/graph/sync/"); refetch(); }}>Rebuild from Postgres</Button>} />
      <div className="mb-3 flex flex-wrap gap-2">
        <Input className="max-w-xs" placeholder="svc:billing-api · inc:INC-1003 · cmp:api-gateway/rate-limiter" value={key} onChange={(e) => setKey(e.target.value)} />
        <Button onClick={() => setFocus(key)}>Explore</Button>
        {[1, 2].map((d) => <Button key={d} variant={depth === d ? "default" : "outline"} onClick={() => setDepth(d)}>depth {d}</Button>)}
        {focus && <Button variant="ghost" onClick={() => { setFocus(""); setKey(""); }}>Overview</Button>}
      </div>
      {data && <GraphView data={data} onSelect={(k) => { setKey(k); setFocus(k); }} />}
      <p className="mt-2 text-xs text-muted-foreground">Click a node to re-centre the graph on it.</p>
    </div>
  );
}
