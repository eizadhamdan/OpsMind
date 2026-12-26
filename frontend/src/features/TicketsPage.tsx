import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";

import { Badge, StatusBadge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Table, TBody, TD, TH, THead, TR } from "@/components/ui/table";
import { get, post, rows } from "@/lib/api";

export default function TicketsPage() {
  const nav = useNavigate();
  const [offset, setOffset] = useState(0);
  const { data } = useQuery({ queryKey: ["tickets", offset], queryFn: () => get(`/ops/tickets/?limit=50&offset=${offset}`) });
  const triage = async (key: string) => {
    const run = await post("/agents/runs/", { workflow: "triage", ticket_key: key });
    nav(`/runs/${run.id}`);
  };
  return (
    <div>
      <PageHeader title="Ticket triage" description="Typed judgments (decision model) + deterministic routing rules. No generative call is needed." />
      <Card><CardContent className="pt-4">
        <Table>
          <THead><TR><TH>Key</TH><TH>Subject</TH><TH>Customer</TH><TH>True queue</TH><TH>Routed to</TH><TH>Status</TH><TH /></TR></THead>
          <TBody>
            {rows(data).map((t: any) => (
              <TR key={t.key}>
                <TD className="font-mono text-xs">{t.key}</TD>
                <TD className="max-w-md"><div className="truncate font-medium">{t.subject}</div><div className="truncate text-xs text-muted-foreground">{t.body}</div></TD>
                <TD className="text-xs">{t.customer}</TD>
                <TD><Badge variant="secondary">{t.labels?.queue}</Badge></TD>
                <TD>{t.routed_to ? <Badge>{t.routed_to}</Badge> : "–"}</TD>
                <TD><StatusBadge status={t.status} /></TD>
                <TD><Button size="sm" variant="outline" onClick={() => triage(t.key)}>Triage</Button></TD>
              </TR>
            ))}
          </TBody>
        </Table>
        <div className="mt-3 flex justify-between">
          <Button size="sm" variant="outline" disabled={offset === 0} onClick={() => setOffset(offset - 50)}>Previous</Button>
          <Button size="sm" variant="outline" disabled={!data?.next} onClick={() => setOffset(offset + 50)}>Next</Button>
        </div>
      </CardContent></Card>
    </div>
  );
}
