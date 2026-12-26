import mermaid from "mermaid";
import { useEffect, useId, useState } from "react";

let renderQueue = Promise.resolve();

export function Mermaid({ code, className }: { code: string; className?: string }) {
  const id = useId().replace(/:/g, "");
  const [svg, setSvg] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    let active = true;
    setSvg("");
    setErr("");

    const render = renderQueue.then(() => {
      const dark = document.documentElement.classList.contains("dark");
      mermaid.initialize({ startOnLoad: false, theme: dark ? "dark" : "neutral", securityLevel: "strict", fontFamily: "Inter, Segoe UI" });
      return mermaid.render(`m${id}`, code);
    });
    renderQueue = render.then(() => undefined, () => undefined);

    render.then(({ svg: renderedSvg }) => {
      if (active) setSvg(renderedSvg);
    }).catch((error: unknown) => {
      if (active) setErr(String(error));
    });

    return () => { active = false; };
  }, [code, id]);
  if (err) return <pre className="text-xs text-red-500">{err}</pre>;
  return <div className={className ?? "overflow-x-auto [&_svg]:mx-auto [&_svg]:max-w-full"} dangerouslySetInnerHTML={{ __html: svg }} />;
}
