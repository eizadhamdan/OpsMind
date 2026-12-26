"""Approach C: open-weight model (Gemma via the Gemini API) -> constrained answer, probabilities from
self-consistency sampling (frequency of each option over N samples, Laplace-smoothed)."""
from __future__ import annotations

import re
import time

from modules.judgments.backends.base import BackendResult, Judgment, expected_score
from modules.judgments.questions import QuestionSpec

ANSWER_RE = re.compile(r"ANSWER:\s*(.+)", re.IGNORECASE)


def match_option(text: str, options: list[str]) -> str | None:
    m = ANSWER_RE.search(text or "")
    ans = (m.group(1) if m else text or "").strip().strip(".'\"` ").lower()
    for o in options:
        if ans == o.lower():
            return o
    for o in sorted(options, key=len, reverse=True):
        if o.lower() in ans:
            return o
    return None


class OpenWeightBackend:
    name = "open_weight"

    def __init__(self, samples: int = 3):
        self.samples = samples

    def judge(self, input_text: str, questions: list[QuestionSpec], model: str | None = None) -> BackendResult:
        from modules.gateway.gateway import get_gateway
        from modules.gateway.prompts import get_prompt

        p = get_prompt("open_weight_judge")
        gw = get_gateway()
        t = time.perf_counter()
        out, tin, tout, calls, used = {}, 0, 0, 0, model or ""
        for q in questions:
            opts = q.options()
            listing = "\n".join(f"- {o}" + (f": {q.criteria[o]}" if q.criteria.get(o) else "") for o in opts)
            counts = {o: 0.0 for o in opts}
            for s in range(self.samples):
                res = gw.generate(role="open_weight", model=model, prompt=p.render(instructions=q.instructions, options=listing,
                                                                                   input=input_text[:12000]),
                                  prompt_ref=p, purpose="judgment.open_weight", temperature=0.0 if s == 0 else 0.9,
                                  use_cache=(s == 0), max_output_tokens=40)
                tin, tout, calls, used = tin + res.input_tokens, tout + res.output_tokens, calls + 1, res.model
                choice = match_option(res.text, opts)
                if choice:
                    counts[choice] += 1
            alpha = 0.5
            total = sum(counts.values()) + alpha * len(opts)
            probs = {o: (c + alpha) / total for o, c in counts.items()}
            conf = max(probs.values())
            if q.type == "noul":
                out[q.name] = Judgment(q.name, "noul", probs["yes"], probs, conf)
            elif q.type == "choice":
                out[q.name] = Judgment(q.name, "choice", max(probs, key=probs.get), probs, conf)
            else:
                out[q.name] = Judgment(q.name, "score", expected_score(probs), probs, conf)
        return BackendResult(self.name, used, out, (time.perf_counter() - t) * 1000, tin, tout, calls)
