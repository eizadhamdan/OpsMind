import { useEffect, useRef, useState } from "react";

import { auth } from "./api";

export type RunEvent = { id: number; type: string; payload: any; at: string };

/** Subscribes to /api/agents/runs/:id/events/ (Server-Sent Events). */
export function useRunEvents(runId?: string) {
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [ended, setEnded] = useState(false);
  const last = useRef(0);

  useEffect(() => {
    if (!runId) return;
    setEvents([]);
    setEnded(false);
    last.current = 0;
    let es: EventSource | null = null;
    let closed = false;
    const open = () => {
      es = new EventSource(`/api/agents/runs/${runId}/events/?token=${auth.token}&after=${last.current}`);
      es.onmessage = (m) => {
        const ev = JSON.parse(m.data) as RunEvent;
        last.current = ev.id;
        setEvents((prev) => [...prev, ev]);
      };
      es.addEventListener("end", () => {
        setEnded(true);
        es?.close();
      });
      es.onerror = () => {
        es?.close();
        if (!closed) setTimeout(open, 2000); // reconnect from last cursor
      };
    };
    open();
    return () => {
      closed = true;
      es?.close();
    };
  }, [runId]);

  return { events, ended };
}
