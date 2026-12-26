import { useQuery } from "@tanstack/react-query";
import { Link, useParams } from "react-router-dom";

import { RunView } from "@/components/RunView";
import { Badge, StatusBadge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get } from "@/lib/api";
import { fmtDate, shortId } from "@/lib/utils";

export function RunsPage() {
  const { data: runs = [] } = useQuery({ queryKey: ["runs"], queryFn: () => get("/agents/runs/"), refetchInterval: 5000 });
  return (
    <div>
      <PageHeader title="Agent runs" description="Every run is checkpointed, auditable and resumable." />
      <Card><CardContent className="pt-4">
        <Table>
          <THead><TR><TH>Run</TH><TH>Request</TH><TH>Workflow</TH><TH>Incident / ticket</TH><TH>Status</TH><TH>Created</TH></TR></THead>
          <TBody>
            {runs.map((r: any) => (
              <TR key={r.id}>
                <TD><Link className="font-mono text-xs text-primary" to={`/runs/${r.id}`}>{shortId(r.id)}</Link></TD>
                <TD className="max-w-md truncate">{r.request}</TD>
                <TD><Badge variant="secondary">{r.workflow}</Badge></TD>
                <TD className="text-xs">{r.incident_key || r.ticket_key || "–"}</TD>
                <TD><StatusBadge status={r.status} /></TD>
                <TD className="text-xs text-muted-foreground">{fmtDate(r.created_at)}</TD>
              </TR>
            ))}
          </TBody>
        </Table>
      </CardContent></Card>
    </div>
  );
}

export function RunDetailPage() {
  const { id } = useParams();
  return (
    <div>
      <PageHeader title="Run" description={id} />
      {id && <RunView runId={id} />}
    </div>
  );
}
