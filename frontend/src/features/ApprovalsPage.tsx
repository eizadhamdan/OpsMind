import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";

import { StatusBadge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Empty, PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get } from "@/lib/api";
import { fmtDate, shortId } from "@/lib/utils";

export default function ApprovalsPage() {
  const { data: approvals = [] } = useQuery({ queryKey: ["approvals"], queryFn: () => get("/workflows/approvals/"), refetchInterval: 5000 });
  const { data: audit = [] } = useQuery({ queryKey: ["audit"], queryFn: () => get("/workflows/audit/") });
  const { data: issues = [] } = useQuery({ queryKey: ["issues"], queryFn: () => get("/workflows/issues/") });
  return (
    <div className="space-y-4">
      <PageHeader title="Approvals & audit" description="The LLM proposes; judgments score; deterministic policy decides; humans approve risky actions." />
      <Card>
        <CardHeader><CardTitle className="text-sm">Approval requests</CardTitle></CardHeader>
        <CardContent>
          {approvals.length === 0 ? <Empty>No approval requests yet.</Empty> : (
            <Table>
              <THead><TR><TH>Run</TH><TH>Action</TH><TH>Reason</TH><TH>Status</TH><TH>Decided by</TH><TH>Requested</TH></TR></THead>
              <TBody>
                {approvals.map((a: any) => (
                  <TR key={a.id}>
                    <TD><Link className="font-mono text-xs text-primary" to={`/runs/${a.run_id}`}>{shortId(a.run_id)}</Link></TD>
                    <TD className="text-xs"><b>{a.action.type}</b> {JSON.stringify(a.action.params)}</TD>
                    <TD className="max-w-sm text-xs">{a.reason}</TD>
                    <TD><StatusBadge status={a.status} /></TD>
                    <TD className="text-xs">{a.decided_by || "–"}</TD>
                    <TD className="text-xs text-muted-foreground">{fmtDate(a.requested_at)}</TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          )}
        </CardContent>
      </Card>
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle className="text-sm">Internal issues & remediation plans</CardTitle></CardHeader>
          <CardContent className="space-y-2 text-sm">
            {issues.map((i: any) => (
              <div key={i.id} className="border-b pb-2 last:border-0"><b>{i.key}</b> [{i.kind}] {i.title} <span className="text-xs text-muted-foreground">{i.team} {i.incident_key}</span>
                {i.body && <pre className="mt-1 whitespace-pre-wrap text-[11px] text-muted-foreground">{i.body}</pre>}</div>
            ))}
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle className="text-sm">Audit trail</CardTitle></CardHeader>
          <CardContent className="max-h-[480px] space-y-1 overflow-auto font-mono text-[11px]">
            {audit.map((a: any) => <div key={a.id}><span className="text-muted-foreground">{fmtDate(a.created_at)}</span> <b>{a.event}</b> {a.actor} {JSON.stringify(a.details).slice(0, 160)}</div>)}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
