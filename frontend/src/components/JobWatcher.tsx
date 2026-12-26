import { useQuery } from "@tanstack/react-query";

import { StatusBadge } from "@/components/ui/badge";
import { Progress } from "@/components/ui/misc";
import { get } from "@/lib/api";

export function JobWatcher({ jobId }: { jobId?: string }) {
  const { data } = useQuery({
    queryKey: ["job", jobId], queryFn: () => get(`/jobs/${jobId}/`), enabled: !!jobId,
    refetchInterval: (q) => (q.state.data && ["succeeded", "failed"].includes(q.state.data.status) ? false : 1500),
  });
  if (!jobId || !data) return null;
  return (
    <div className="space-y-2 rounded-md border p-3 text-sm">
      <div className="flex items-center justify-between"><span className="font-medium">{data.kind}</span><StatusBadge status={data.status} /></div>
      <Progress value={data.progress} />
      <div className="text-xs text-muted-foreground">{data.message}</div>
      {data.status !== "running" && Object.keys(data.result ?? {}).length > 0 && (
        <pre className="max-h-48 overflow-auto rounded bg-muted p-2 text-[11px]">{JSON.stringify(data.result, null, 2)}</pre>
      )}
    </div>
  );
}
