"""Synthetic technical PDFs (architecture docs with diagrams, runbooks, release notes with tables,
scanned memos, postmortems with charts) + retrieval ground truth (qrels).

Pure functions over plain dicts — no Django — so they are unit-testable.
Facts are deliberately placed in different modalities (text, table, diagram-only, scanned image) so the
retrieval benchmark can measure how document complexity affects each retriever.
"""
from __future__ import annotations

import io
import math
import textwrap
from dataclasses import dataclass, field
from typing import Any

import matplotlib
from reportlab import rl_config

matplotlib.use("Agg")
rl_config.invariant = 1  # deterministic PDFs -> unchanged content is detected as an existing version
import matplotlib.pyplot as plt  # noqa: E402
from PIL import Image, ImageDraw, ImageFilter, ImageFont  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet  # noqa: E402
from reportlab.lib.units import cm  # noqa: E402
from reportlab.platypus import (Image as RLImage, PageBreak, Paragraph, SimpleDocTemplate, Spacer,  # noqa: E402
                                Table, TableStyle)

STYLES = getSampleStyleSheet()


@dataclass
class GeneratedDoc:
    title: str
    doc_type: str
    pdf: bytes
    qrels: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


def _build(story: list) -> bytes:
    buf = io.BytesIO()
    SimpleDocTemplate(buf, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2 * cm,
                      bottomMargin=2 * cm).build(story)
    return buf.getvalue()


def _png(fig) -> bytes:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, bbox_inches="tight", metadata={"Software": None})
    plt.close(fig)
    return buf.getvalue()


def _p(text: str, style: str = "BodyText"):
    return Paragraph(text, STYLES[style])


# ------------------------------------------------------------------ diagrams
def dependency_diagram(service: str, deps: list[str], dependents: list[str], components: list[str]) -> bytes:
    fig, ax = plt.subplots(figsize=(7.5, 5))
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    def box(x, y, label, color):
        ax.add_patch(plt.Rectangle((x - 1.4, y - 0.45), 2.8, 0.9, facecolor=color, edgecolor="#334155", lw=1.2))
        ax.text(x, y, label, ha="center", va="center", fontsize=8.5)

    box(5, 5, service, "#99f6e4")
    for i, c in enumerate(components):
        ax.text(5, 4.25 - i * 0.35, f"· {c}", ha="center", fontsize=7, color="#0f766e")
    for i, d in enumerate(deps):
        x = 1.6 + i * (6.8 / max(1, len(deps) - 1)) if len(deps) > 1 else 5
        box(x, 1.2, d, "#e0e7ff")
        ax.annotate("", xy=(x, 1.65), xytext=(5, 4.55), arrowprops=dict(arrowstyle="->", color="#4338ca"))
    for i, d in enumerate(dependents):
        x = 1.6 + i * (6.8 / max(1, len(dependents) - 1)) if len(dependents) > 1 else 5
        box(x, 8.8, d, "#fef3c7")
        ax.annotate("", xy=(5, 5.45), xytext=(x, 8.35), arrowprops=dict(arrowstyle="->", color="#b45309"))
    ax.text(0.1, 9.8, "calls →", fontsize=7, color="#64748b")
    return _png(fig)


def metric_chart(metric: str, values: list[float], spike_index: int, title: str) -> bytes:
    fig, ax = plt.subplots(figsize=(7, 2.8))
    ax.plot(range(len(values)), values, color="#0f766e")
    ax.axvline(spike_index, color="#dc2626", ls="--", lw=1)
    ax.set_title(title, fontsize=9)
    ax.set_xlabel("hours")
    ax.set_ylabel(metric)
    ax.grid(alpha=0.3)
    return _png(fig)


def scanned_page_image(lines: list[str]) -> bytes:
    """Renders text as a slightly rotated, noisy 'scan' — there is NO text layer in the PDF."""
    img = Image.new("L", (1240, 1754), 245)
    draw = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    y = 120
    for line in lines:
        for wrapped in textwrap.wrap(line, 70) or [""]:
            draw.text((110, y), wrapped, fill=35, font=font)
            y += 40
        y += 12
    img = img.rotate(0.7, fillcolor=245).filter(ImageFilter.GaussianBlur(0.6))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return buf.getvalue()


# ------------------------------------------------------------------ documents
def architecture_doc(svc: dict) -> GeneratedDoc:
    title = f"Architecture: {svc['key']}"
    story = [_p(title, "Title"), _p(svc["description"]),
             _p(f"Owner team: {svc['team']}. Tier {svc['tier']} service. "
                f"{'Production' if svc['is_production'] else 'Non-production'} environment."),
             Spacer(1, 10), _p("Components", "Heading2")]
    rows = [["Component", "Implementation", "Responsibility"]]
    for c in svc["components"]:
        rows.append([c["name"], c["implementation"], f"{c['name'].replace('-', ' ')} for {svc['key']}"])
    t = Table(rows, colWidths=[5 * cm, 5 * cm, 7 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ccfbf1"))]))
    story += [t, PageBreak(), _p("Figure 1. Runtime dependencies", "Heading2"),
              _p("The diagram below shows runtime call relationships."),  # dependency names ONLY in the image
              RLImage(io.BytesIO(dependency_diagram(svc["key"], svc["depends_on"], svc["dependents"],
                                                    [c["name"] for c in svc["components"]])), width=16 * cm, height=10.6 * cm)]
    qrels = [
        {"query": f"Which implementation does the {c['name']} component of {svc['key']} use?", "doc_title": title,
         "page": 1, "complexity": "table", "answer": c["implementation"]}
        for c in svc["components"][:2]
    ]
    if svc["depends_on"]:
        qrels.append({"query": f"Which downstream services does {svc['key']} call at runtime?", "doc_title": title,
                      "page": 2, "complexity": "diagram", "answer": ", ".join(svc["depends_on"])})
    return GeneratedDoc(title, "architecture", _build(story), qrels, {"service": svc["key"]})


def runbook_doc(svc: dict, modes: list[dict]) -> GeneratedDoc:
    title = f"Runbook: {svc['key']}"
    story = [_p(title, "Title"), _p(f"Operational procedures for {svc['name']} ({svc['key']}). "
                                    f"Escalate to {svc['team']} on-call.")]
    qrels = []
    for i, fm in enumerate(modes):
        if i:
            story.append(PageBreak())
        story += [_p(f"Procedure: {fm['title']}", "Heading2"),
                  _p(f"Typical symptoms: {'; '.join(fm['symptoms'])}."),
                  _p(f"Primary signal: <b>{fm['metric']}</b>. Mitigation runbook id: <b>{fm['runbook']}</b>.")]
        for n, step in enumerate(fm["procedure"], 1):
            story.append(_p(f"{n}. {step}"))
        qrels.append({"query": f"How do I mitigate {fm['title']} in {svc['key']}?", "doc_title": title,
                      "page": i + 1, "complexity": "text", "answer": fm["runbook"]})
    return GeneratedDoc(title, "runbook", _build(story), qrels, {"service": svc["key"], "modes": [m["key"] for m in modes]})


def release_notes_doc(service: str, version: str, released_at: str, changes: list[dict]) -> GeneratedDoc:
    title = f"Release notes: {service} {version}"
    rows = [["Component", "Type", "Change", "Risk"]]
    for ch in changes:
        rows.append([ch["component"], ch["change_type"], Paragraph(ch["description"], STYLES["BodyText"]), ch["risk"]])
    t = Table(rows, colWidths=[4 * cm, 2.6 * cm, 8.4 * cm, 1.8 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e0e7ff"))]))
    story = [_p(title, "Title"), _p(f"Released {released_at}."), Spacer(1, 8), t]
    qrels = [{"query": f"What changed in {ch['component']} in {service} {version}?", "doc_title": title, "page": 1,
              "complexity": "table", "answer": ch["description"]} for ch in changes[:2]]
    return GeneratedDoc(title, "release_notes", _build(story), qrels, {"service": service, "version": version})


def scanned_memo_doc(batch: str, facts: list[tuple[str, str, str]]) -> GeneratedDoc:
    """facts: (query, line, answer). Image-only page -> needs OCR / visual retrieval."""
    title = f"Operations memo (scanned): {batch}"
    lines = ["NIMBUS OPERATIONS MEMO", f"Batch {batch}", ""] + [f[1] for f in facts]
    img = scanned_page_image(lines)
    story = [RLImage(io.BytesIO(img), width=17 * cm, height=24 * cm)]
    qrels = [{"query": q, "doc_title": title, "page": 1, "complexity": "scanned", "answer": a} for q, _, a in facts]
    return GeneratedDoc(title, "scanned_memo", _build(story), qrels, {"batch": batch})


def postmortem_doc(inc: dict) -> GeneratedDoc:
    title = f"Postmortem: {inc['key']}"
    base = [20 + 3 * math.sin(i / 3) for i in range(48)]
    spike = 24
    values = [v * (4.5 if spike <= i < spike + 6 else 1) for i, v in enumerate(base)]
    story = [_p(title, "Title"), _p(f"<b>{inc['title']}</b>"),
             _p(f"Service: {inc['service']} · Component: {inc['component']} · Severity: SEV{inc['severity']} · "
                f"Opened: {inc['opened_at']}"),
             _p("Summary", "Heading2"), _p(inc["description"]),
             _p("Root cause", "Heading2"), _p(inc["root_cause"]),
             _p("Resolution", "Heading2"), _p(inc["resolution"]),
             RLImage(io.BytesIO(metric_chart(inc["metric"], values, spike, f"{inc['metric']} around {inc['key']}")),
                     width=16 * cm, height=6.4 * cm)]
    qrels = [{"query": f"What was the root cause of {inc['key']}?", "doc_title": title, "page": 1,
              "complexity": "text", "answer": inc["root_cause"]}]
    return GeneratedDoc(title, "incident_report", _build(story), qrels, {"incident": inc["key"]})
