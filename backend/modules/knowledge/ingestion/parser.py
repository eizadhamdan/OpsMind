"""Turns raw files into pages: text layer, rendered image, table/figure/scanned detection."""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field


@dataclass
class ParsedPage:
    number: int
    text: str
    image_png: bytes | None = None
    width: float = 0
    height: float = 0
    is_scanned: bool = False
    has_table: bool = False
    has_figure: bool = False
    highlight_source: object | None = field(default=None, repr=False)  # fitz page for bbox lookup

    @property
    def complexity(self) -> str:
        if self.is_scanned:
            return "scanned"
        if self.has_figure and not self.has_table:
            return "diagram"
        if self.has_table:
            return "table"
        return "text"


def parse_pdf(data: bytes, dpi: int = 110) -> tuple[list[ParsedPage], object]:
    import fitz

    doc = fitz.open(stream=data, filetype="pdf")
    pages = []
    for i, page in enumerate(doc):
        text = page.get_text("text") or ""
        try:
            n_tables = len(page.find_tables().tables)
        except Exception:
            n_tables = 0
        images = page.get_images(full=True)
        try:
            drawings = len(page.get_drawings())
        except Exception:
            drawings = 0
        stripped = text.strip()
        is_scanned = len(stripped) < 40 and bool(images)
        has_figure = (bool(images) and not is_scanned) or drawings > 40
        pix = page.get_pixmap(dpi=dpi)
        pages.append(ParsedPage(number=i + 1, text=text, image_png=pix.tobytes("png"), width=page.rect.width,
                                height=page.rect.height, is_scanned=is_scanned, has_table=n_tables > 0,
                                has_figure=has_figure, highlight_source=page))
    return pages, doc


def parse_markdown(data: bytes, max_chars: int = 3500) -> list[ParsedPage]:
    text = data.decode("utf-8", errors="ignore")
    sections = re.split(r"\n(?=#{1,3} )", text)
    pages, buf = [], ""
    for sec in sections:
        if len(buf) + len(sec) > max_chars and buf:
            pages.append(buf)
            buf = ""
        buf += ("\n" if buf else "") + sec
        while len(buf) > max_chars * 1.5:
            pages.append(buf[:max_chars])
            buf = buf[max_chars:]
    if buf.strip():
        pages.append(buf)
    return [ParsedPage(number=i + 1, text=p, has_table="|---" in p or "| ---" in p) for i, p in enumerate(pages)]


def parse_csv(data: bytes, rows_per_page: int = 40) -> list[ParsedPage]:
    reader = list(csv.DictReader(io.StringIO(data.decode("utf-8", errors="ignore"))))
    pages = []
    for start in range(0, len(reader), rows_per_page):
        rows = reader[start:start + rows_per_page]
        text = "\n".join("; ".join(f"{k}: {v}" for k, v in row.items()) for row in rows)
        pages.append(ParsedPage(number=len(pages) + 1, text=text, has_table=True))
    return pages


def parse_image(data: bytes) -> list[ParsedPage]:
    from PIL import Image

    img = Image.open(io.BytesIO(data))
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    return [ParsedPage(number=1, text="", image_png=buf.getvalue(), width=img.width, height=img.height, is_scanned=True)]


def find_bboxes(fitz_page, chunk: str, max_lines: int = 6) -> list[list[float]]:
    """Locate a chunk on the page -> normalized rectangles for UI highlighting."""
    if fitz_page is None:
        return []
    w, h = fitz_page.rect.width or 1, fitz_page.rect.height or 1
    boxes = []
    for line in [ln.strip() for ln in chunk.splitlines() if len(ln.strip()) > 8][:max_lines]:
        try:
            for r in fitz_page.search_for(line[:70])[:2]:
                boxes.append([round(r.x0 / w, 4), round(r.y0 / h, 4), round(r.x1 / w, 4), round(r.y1 / h, 4)])
        except Exception:
            continue
    return boxes
