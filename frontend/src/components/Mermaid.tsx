import mermaid from "mermaid";
import { useEffect, useId, useState } from "react";

let initialised = false;

export function Mermaid({ code, className }: { code: string; className?: string }) {
  const id = useId().replace(/:/g, "");
  const [svg, setSvg] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    const dark = document.documentElement.classList.contains("dark");
    if (!initialised) initialised = true;
    mermaid.initialize({ startOnLoad: false, theme: dark ? "dark" : "neutral", securityLevel: "strict", fontFamily: "Inter, Segoe UI" });
    mermaid.render(`m${id}`, code).then((r) => { setSvg(r.svg); setErr(""); }).catch((e) => setErr(String(e)));
  }, [code, id]);
  if (err) return <pre className="text-xs text-red-500">{err}</pre>;
  return <div className={className ?? "overflow-x-auto [&_svg]:mx-auto [&_svg]:max-w-full"} dangerouslySetInnerHTML={{ __html: svg }} />;
}
