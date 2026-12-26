import { useQuery } from "@tanstack/react-query";

import { Markdown } from "@/components/Markdown";
import { Mermaid } from "@/components/Mermaid";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { PageHeader } from "@/components/ui/misc";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { get } from "@/lib/api";

import { SECTIONS } from "./howitworks/content";

function LiveWorkflowGraphs() {
  const { data: workflows = [] } = useQuery({ queryKey: ["workflows"], queryFn: () => get("/agents/workflows/") });
  const first = workflows[0]?.key;
  if (!first) return null;
  return (
    <Tabs defaultValue={first}>
      <TabsList>{workflows.map((w: any) => <TabsTrigger key={w.key} value={w.key}>{w.key}</TabsTrigger>)}</TabsList>
      {workflows.map((w: any) => (
        <TabsContent key={w.key} value={w.key}>
          <p className="mb-2 text-xs text-muted-foreground">{w.description}</p>
          <WorkflowGraph workflow={w.key} />
        </TabsContent>
      ))}
    </Tabs>
  );
}

function WorkflowGraph({ workflow }: { workflow: string }) {
  const { data } = useQuery({ queryKey: ["wf-graph", workflow], queryFn: () => get(`/agents/workflows/${workflow}/graph/`) });
  return data ? <Mermaid code={data.mermaid} /> : null;
}

export default function HowItWorksPage() {
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[220px_minmax(0,1fr)]">
      <nav className="sticky top-6 hidden h-fit space-y-1 text-sm xl:block">
        {SECTIONS.map((s) => <a key={s.id} href={`#${s.id}`} className="block rounded px-2 py-1 text-muted-foreground hover:bg-muted hover:text-foreground">{s.title}</a>)}
      </nav>
      <div className="max-w-5xl space-y-6">
        <PageHeader title="How OpsMind works" description="Architecture, data flows, engines, algorithms and technology — with diagrams." />
        {SECTIONS.map((s) => (
          <Card key={s.id} id={s.id} className="scroll-mt-6">
            <CardHeader><CardTitle>{s.title}</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              <p className="text-sm leading-relaxed">{s.intro}</p>
              {s.diagrams?.map((d) => (
                <div key={d.title} className="rounded-md border bg-background p-3">
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">{d.title}</div>
                  <Mermaid code={d.code} />
                </div>
              ))}
              {s.id === "agents" && (
                <div className="rounded-md border bg-background p-3">
                  <div className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">Workflow graphs (generated from LangGraph)</div>
                  <LiveWorkflowGraphs />
                </div>
              )}
              {s.body && <Markdown>{s.body}</Markdown>}
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
