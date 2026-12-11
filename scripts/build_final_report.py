"""Render reports/FINAL_REPORT.md to an accessible, page-limited PDF draft."""

from __future__ import annotations

import html
import math
import re
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    BaseDocTemplate,
    Flowable,
    Frame,
    ListFlowable,
    ListItem,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE = PROJECT_ROOT / "reports" / "FINAL_REPORT.md"
OUTPUT = PROJECT_ROOT / "output" / "pdf" / "ServiceMate_V10_Assignment_Report_DRAFT.pdf"
INK = colors.HexColor("#172B3A")
TEAL = colors.HexColor("#126E72")
PALE = colors.HexColor("#EAF4F3")
LINE = colors.HexColor("#C9D8DC")
MUTED = colors.HexColor("#52636B")


def inline_markup(source: str) -> str:
    escaped = html.escape(source, quote=False)

    def link_replacement(match: re.Match[str]) -> str:
        label = match.group(1)
        target = html.escape(match.group(2), quote=True)
        return f'<link href="{target}" color="#126E72">{label}</link>'

    escaped = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link_replacement, escaped)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"\*(.+?)\*", r"<i>\1</i>", escaped)
    return escaped


class ArchitectureDiagram(Flowable):
    def __init__(self) -> None:
        super().__init__()
        self.width = 503
        self.height = 142

    def draw(self) -> None:
        canvas = self.canv

        def box(x: float, y: float, width: float, height: float, title: str, detail: str) -> None:
            canvas.setFillColor(PALE)
            canvas.setStrokeColor(TEAL)
            canvas.roundRect(x, y, width, height, 6, stroke=1, fill=1)
            canvas.setFillColor(INK)
            canvas.setFont("Helvetica-Bold", 8)
            canvas.drawCentredString(x + width / 2, y + height - 15, title)
            canvas.setFont("Helvetica", 6.5)
            for index, line in enumerate(detail.split("\n")):
                canvas.drawCentredString(x + width / 2, y + height - 29 - index * 9, line)

        def arrow(x1: float, y1: float, x2: float, y2: float) -> None:
            canvas.setStrokeColor(TEAL)
            canvas.setFillColor(TEAL)
            canvas.setLineWidth(1.1)
            canvas.line(x1, y1, x2, y2)
            angle = math.atan2(y2 - y1, x2 - x1)
            size = 5
            points = [
                (x2, y2),
                (x2 - size * math.cos(angle - 0.42), y2 - size * math.sin(angle - 0.42)),
                (x2 - size * math.cos(angle + 0.42), y2 - size * math.sin(angle + 0.42)),
            ]
            path = canvas.beginPath()
            path.moveTo(*points[0])
            path.lineTo(*points[1])
            path.lineTo(*points[2])
            path.close()
            canvas.drawPath(path, stroke=0, fill=1)

        box(12, 91, 98, 38, "Customer", "browser request")
        box(137, 91, 98, 38, "Streamlit UI", "session transcript")
        box(262, 91, 104, 38, "FastAPI", "prompt + tool loop")
        box(393, 91, 98, 38, "LLM provider", "Gemini or Groq")
        box(138, 20, 98, 38, "Telemetry", "redacted JSONL")
        box(262, 20, 104, 38, "Tool registry", "13 validated tools")
        box(393, 20, 98, 38, "SQLite", "records + memory")

        arrow(110, 110, 137, 110)
        arrow(235, 110, 262, 110)
        arrow(366, 110, 393, 110)
        arrow(399, 91, 368, 91)
        arrow(314, 91, 314, 58)
        arrow(366, 39, 393, 39)
        arrow(262, 93, 232, 58)
        canvas.setFillColor(MUTED)
        canvas.setFont("Helvetica-Oblique", 6.5)
        canvas.drawCentredString(self.width / 2, 5, "Chat stays in the UI session; service records, memory, and pending approvals persist in SQLite.")


def make_styles():
    base = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("ReportTitle", parent=base["Title"], fontName="Helvetica-Bold", fontSize=19, leading=22, textColor=TEAL, alignment=TA_LEFT, spaceAfter=7),
        "h2": ParagraphStyle("Section", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=12, leading=15, textColor=TEAL, spaceBefore=8, spaceAfter=5, keepWithNext=True),
        "h3": ParagraphStyle("Subsection", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=9, leading=11, textColor=INK, spaceBefore=5, spaceAfter=3, keepWithNext=True),
        "body": ParagraphStyle("ReportBody", parent=base["BodyText"], fontName="Helvetica", fontSize=8, leading=10.6, textColor=INK, alignment=TA_LEFT, spaceAfter=5),
        "meta": ParagraphStyle("ReportMeta", parent=base["BodyText"], fontName="Helvetica", fontSize=8, leading=10, textColor=MUTED, spaceAfter=4),
        "table": ParagraphStyle("ReportTable", parent=base["BodyText"], fontName="Helvetica", fontSize=6.6, leading=8.3, textColor=INK, spaceAfter=0),
        "table_head": ParagraphStyle("ReportTableHead", parent=base["BodyText"], fontName="Helvetica-Bold", fontSize=6.7, leading=8.3, textColor=colors.white, spaceAfter=0),
        "small": ParagraphStyle("ReportSmall", parent=base["BodyText"], fontName="Helvetica", fontSize=7, leading=9, textColor=MUTED, spaceAfter=4),
    }


def split_table_row(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def markdown_story(markdown: str, styles: dict[str, ParagraphStyle], width: float):
    lines = markdown.splitlines()
    story = []
    index = 0
    bullet_items: list[str] = []

    def flush_bullets() -> None:
        nonlocal bullet_items
        if bullet_items:
            items = [ListItem(Paragraph(inline_markup(item), styles["body"]), leftIndent=9) for item in bullet_items]
            story.append(ListFlowable(items, bulletType="bullet", start="circle", leftIndent=15, bulletFontName="Helvetica", bulletFontSize=5, spaceAfter=4))
            bullet_items = []

    while index < len(lines):
        line = lines[index].strip()
        if not line:
            flush_bullets()
            index += 1
            continue

        if line == "<!-- ARCHITECTURE_DIAGRAM -->":
            flush_bullets()
            story.extend([Spacer(1, 3), ArchitectureDiagram(), Spacer(1, 5)])
            index += 1
            continue

        if line.startswith("|"):
            flush_bullets()
            raw_rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                raw_rows.append(split_table_row(lines[index]))
                index += 1
            rows = [row for row in raw_rows if not all(re.fullmatch(r":?-{3,}:?", cell.replace(" ", "")) for cell in row)]
            if rows:
                data = []
                for row_index, row in enumerate(rows):
                    style = styles["table_head"] if row_index == 0 else styles["table"]
                    data.append([Paragraph(inline_markup(cell), style) for cell in row])
                col_count = max(len(row) for row in data)
                col_widths = [width / col_count] * col_count
                table = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
                table.setStyle(TableStyle([
                    ("BACKGROUND", (0, 0), (-1, 0), TEAL),
                    ("BACKGROUND", (0, 1), (-1, -1), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.35, LINE),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                    ("TOPPADDING", (0, 0), (-1, -1), 3),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ]))
                story.extend([table, Spacer(1, 5)])
            continue

        if line.startswith("# "):
            flush_bullets()
            story.append(Paragraph(inline_markup(line[2:]), styles["h1"]))
            index += 1
            continue
        if line.startswith("## "):
            flush_bullets()
            story.append(Paragraph(inline_markup(line[3:]), styles["h2"]))
            index += 1
            continue
        if line.startswith("### "):
            flush_bullets()
            story.append(Paragraph(inline_markup(line[4:]), styles["h3"]))
            index += 1
            continue
        if line.startswith("- "):
            bullet_items.append(line[2:])
            index += 1
            continue

        flush_bullets()
        paragraph_lines = [line]
        index += 1
        while index < len(lines):
            following = lines[index].strip()
            if not following or following.startswith(("# ", "## ", "### ", "|", "- ")) or following == "<!-- ARCHITECTURE_DIAGRAM -->":
                break
            paragraph_lines.append(following)
            index += 1
        text = " ".join(paragraph_lines)
        style = styles["meta"] if text.startswith("**AIMLCZG521") or text.startswith("**Domain:") or text.startswith("**Prepared:") or text.startswith("**Status:") else styles["body"]
        story.append(Paragraph(inline_markup(text), style))

    flush_bullets()
    return story


def draw_page(canvas, doc) -> None:
    canvas.saveState()
    width, height = A4
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(16 * mm, height - 16 * mm, width - 16 * mm, height - 16 * mm)
    canvas.setFont("Helvetica", 7)
    canvas.setFillColor(MUTED)
    canvas.drawString(16 * mm, height - 12 * mm, "FIXORA HOMECARE  |  SERVICEMATE  |  TECHNICAL DRAFT")
    canvas.line(16 * mm, 13 * mm, width - 16 * mm, 13 * mm)
    canvas.drawString(16 * mm, 8.5 * mm, "Group 117 / V10 - team review required")
    canvas.drawRightString(width - 16 * mm, 8.5 * mm, f"Page {doc.page}")
    canvas.restoreState()


def main() -> None:
    source = SOURCE.read_text(encoding="utf-8")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    styles = make_styles()
    doc = BaseDocTemplate(
        str(OUTPUT),
        pagesize=A4,
        leftMargin=16 * mm,
        rightMargin=16 * mm,
        topMargin=21 * mm,
        bottomMargin=19 * mm,
        title="ServiceMate Assignment Report - Technical Draft",
        author="Fixora HomeCare ServiceMate team draft",
    )
    frame = Frame(doc.leftMargin, doc.bottomMargin, doc.width, doc.height, id="main", leftPadding=0, rightPadding=0, topPadding=0, bottomPadding=0)
    doc.addPageTemplates([PageTemplate(id="report", frames=[frame], onPage=draw_page)])
    story = markdown_story(source, styles, doc.width)
    doc.build(story)
    page_count = len(PdfReader(str(OUTPUT)).pages)
    if page_count > 10:
        OUTPUT.unlink(missing_ok=True)
        raise SystemExit(f"Generated report is {page_count} pages; the assignment limit is 10.")
    print(f"PDF: {OUTPUT}")
    print(f"Pages: {page_count} / 10 maximum")
    print(f"Bytes: {OUTPUT.stat().st_size}")


if __name__ == "__main__":
    main()
