#!/usr/bin/env python3
"""Render the project's Markdown documents to styled PDFs.

Google Drive does not render HTML — it shows .html as a download. It *does* preview PDF
natively, so PDF is the format to share. This produces one PDF per document plus a combined
"everything" PDF, styled to match the HTML build.

Requires reportlab:  python -m pip install reportlab

    python tools/build_pdf.py
"""

import os
import re
import sys

try:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import (
        BaseDocTemplate, Frame, PageTemplate, Paragraph, Preformatted,
        Spacer, Table, TableStyle, KeepTogether,
    )
except ImportError:
    sys.exit("reportlab is required:  python -m pip install reportlab")

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SRC_DIR = os.path.join(HERE, "source")

# (source markdown in tools/source, output pdf relative to project root, title)
DOCS = [
    ("README.md", "Short Version Readme.pdf", "Short Version Readme"),
    ("01-DETAILED-ISSUES.md", "docs/01-DETAILED-ISSUES.pdf", "Detailed Issues"),
    ("02-HUMAN-INSTRUCTIONS.md", "docs/02-HUMAN-INSTRUCTIONS.pdf", "Human Instructions"),
    ("app-README.md", "app/README.pdf", "App Source"),
]

INK      = colors.HexColor("#1f2328")
MUTED    = colors.HexColor("#59636e")
ACCENT   = colors.HexColor("#0969da")
LINE     = colors.HexColor("#d1d9e0")
CODEBG   = colors.HexColor("#f6f8fa")
OKCOL    = colors.HexColor("#1a7f37")
BADCOL   = colors.HexColor("#cf222e")
WARNCOL  = colors.HexColor("#9a6700")
WARNBG   = colors.HexColor("#fff8c5")
NOTEBG   = colors.HexColor("#ddf4ff")
ZEBRA    = colors.HexColor("#fbfcfd")

PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
CONTENT_W = PAGE_W - 2 * MARGIN


def styles():
    ss = getSampleStyleSheet()
    return {
        "h1": ParagraphStyle("h1", parent=ss["Heading1"], fontName="Helvetica-Bold",
                             fontSize=20, leading=25, textColor=INK,
                             spaceBefore=0, spaceAfter=10),
        "h2": ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold",
                             fontSize=14, leading=18, textColor=INK,
                             spaceBefore=16, spaceAfter=7),
        "h3": ParagraphStyle("h3", parent=ss["Heading3"], fontName="Helvetica-Bold",
                             fontSize=11.5, leading=15, textColor=INK,
                             spaceBefore=12, spaceAfter=5),
        "body": ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica",
                               fontSize=9.4, leading=13.6, textColor=INK,
                               spaceBefore=0, spaceAfter=6, alignment=TA_LEFT),
        "cell": ParagraphStyle("cell", fontName="Helvetica", fontSize=8.4,
                               leading=11.4, textColor=INK),
        "cellh": ParagraphStyle("cellh", fontName="Helvetica-Bold", fontSize=8.4,
                                leading=11.4, textColor=INK),
        "quote": ParagraphStyle("quote", fontName="Helvetica", fontSize=9.2,
                                leading=13.2, textColor=colors.HexColor("#0a3069")),
        "li": ParagraphStyle("li", fontName="Helvetica", fontSize=9.4, leading=13.4,
                             textColor=INK, leftIndent=12, bulletIndent=3,
                             spaceBefore=1, spaceAfter=2),
    }


ST = styles()


def esc(t):
    return (t.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def inline(text):
    """Markdown inline -> reportlab mini-html."""
    t = esc(text)
    # code spans: protect first
    spans = []

    def stash(m):
        spans.append(m.group(1))
        return f"\x00{len(spans) - 1}\x00"

    t = re.sub(r"`([^`]+)`", stash, t)

    def link(m):
        text, href = m.group(1), m.group(2)
        # Internal anchors have no meaning in a PDF and ReportLab rejects them, so keep
        # only the visible text.
        if href.startswith("#"):
            return text
        return f'<link href="{href}" color="#0969da">{text}</link>'

    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", link, t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<i>\1</i>", t)

    t = t.replace("✓", f'<font color="#1a7f37"><b>YES</b></font>')
    t = t.replace("✗", f'<font color="#cf222e"><b>NO</b></font>')
    t = t.replace("⚠️", '<font color="#9a6700"><b>!</b></font>')
    t = t.replace("⚠", '<font color="#9a6700"><b>!</b></font>')

    for i, code in enumerate(spans):
        t = t.replace(f"\x00{i}\x00",
                      f'<font face="Courier" color="#1f2328" backColor="#f6f8fa">{code}</font>')
    return t


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def parse(md):
    """Markdown -> list of (kind, payload) blocks."""
    lines = md.split("\n")
    blocks = []
    i = 0
    para = []

    def flush():
        if para:
            blocks.append(("p", " ".join(para)))
            para.clear()

    while i < len(lines):
        line = lines[i]

        if line.startswith("```"):
            flush()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(lines[i])
                i += 1
            i += 1
            blocks.append(("code", "\n".join(buf)))
            continue

        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|?\s*$", lines[i + 1]):
            flush()
            head = split_row(line)
            aligns = []
            for c in split_row(lines[i + 1]):
                if c.startswith(":") and c.endswith(":"):
                    aligns.append("CENTER")
                elif c.endswith(":"):
                    aligns.append("RIGHT")
                else:
                    aligns.append("LEFT")
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            blocks.append(("table", (head, rows, aligns)))
            continue

        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush()
            blocks.append((f"h{min(len(m.group(1)), 3)}", m.group(2)))
            i += 1
            continue

        if re.match(r"^\s*(---|\*\*\*|___)\s*$", line):
            flush()
            blocks.append(("hr", None))
            i += 1
            continue

        if line.startswith(">"):
            flush()
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(re.sub(r"^>\s?", "", lines[i]))
                i += 1
            # parse the inner content recursively so code fences, lists and paragraphs
            # inside a callout render properly instead of becoming literal text
            blocks.append(("quote", parse("\n".join(buf))))
            continue

        m = re.match(r"^\s*[-*]\s+(.*)$", line)
        if m:
            flush()
            blocks.append(("li", m.group(1)))
            i += 1
            continue

        m = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m:
            flush()
            blocks.append(("li", m.group(1)))
            i += 1
            continue

        if not line.strip():
            flush()
            i += 1
            continue

        para.append(line.strip())
        i += 1

    flush()
    return blocks


def build_table(head, rows, aligns):
    ncol = len(head)
    data = [[Paragraph(inline(c), ST["cellh"]) for c in head]]
    for r in rows:
        r = (r + [""] * ncol)[:ncol]
        data.append([Paragraph(inline(c), ST["cell"]) for c in r])

    # Column widths from real text metrics, not character counts. Each column gets at
    # least the width of its widest single word (plus padding) so short cells such as
    # "AYN Odin 3" never wrap, and remaining space is shared by content length.
    from reportlab.pdfbase.pdfmetrics import stringWidth

    PAD = 10  # left+right padding in points
    SIZE = 8.4

    def measure(text):
        """Width of a cell as it will actually render.

        Code spans are drawn in Courier and bold spans in Helvetica-Bold, both of which are
        wider than plain Helvetica. Measuring everything as Helvetica under-sizes columns
        that contain paths like `/sdcard/xreal_fix.sh`, and ReportLab then breaks the token
        mid-word.
        """
        total = 0.0
        # split on `code` spans; odd indexes are code
        for i, part in enumerate(re.split(r"`([^`]*)`", text)):
            if i % 2 == 1:
                total += stringWidth(part, "Courier", SIZE)
            else:
                # handle **bold** inside the non-code part
                for j, sub in enumerate(re.split(r"\*\*([^*]*)\*\*", part)):
                    font = "Helvetica-Bold" if j % 2 == 1 else "Helvetica"
                    total += stringWidth(sub, font, SIZE)
        return total

    def col_min(c):
        """Minimum width so the cell never breaks awkwardly.

        A cell with no spaces is an identifier or path and ReportLab will break it at '/',
        so it needs its full width. A cell with spaces can wrap, so only its longest word
        must fit.
        """
        cells = [head[c] if c < len(head) else ""] + [r[c] if c < len(r) else "" for r in rows]
        widest = 0.0
        for cell in cells:
            cell = cell.strip()
            if not cell:
                continue
            if " " not in cell:
                widest = max(widest, measure(cell))
            else:
                for w in re.split(r"\s+", cell):
                    if w:
                        widest = max(widest, measure(w))
        return widest + PAD

    def col_want(c):
        cells = [head[c] if c < len(head) else ""] + [r[c] if c < len(r) else "" for r in rows]
        return max((measure(x) for x in cells), default=0) + PAD

    mins = [col_min(c) for c in range(ncol)]
    wants = [col_want(c) for c in range(ncol)]

    avail = CONTENT_W
    if sum(mins) >= avail:
        widths = [avail * m / sum(mins) for m in mins]
    else:
        extra = avail - sum(mins)
        want_extra = [max(w - m, 1) for w, m in zip(wants, mins)]
        tot_extra = sum(want_extra)
        widths = [m + extra * e / tot_extra for m, e in zip(mins, want_extra)]

    t = Table(data, colWidths=widths, repeatRows=1, hAlign="LEFT")
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), CODEBG),
        ("GRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]
    for r in range(1, len(data)):
        if r % 2 == 0:
            style.append(("BACKGROUND", (0, r), (-1, r), ZEBRA))
    for c, a in enumerate(aligns[:ncol]):
        style.append(("ALIGN", (c, 0), (c, -1), a))
    t.setStyle(TableStyle(style))
    return t


def story_for(md):
    return story_for_blocks(parse(md))


def story_for_blocks(blocks):
    flow = []
    for kind, payload in blocks:
        if kind == "h1":
            flow.append(Paragraph(inline(payload), ST["h1"]))
            flow.append(Spacer(1, 4))
        elif kind == "h2":
            flow.append(Paragraph(inline(payload), ST["h2"]))
        elif kind == "h3":
            flow.append(Paragraph(inline(payload), ST["h3"]))
        elif kind == "p":
            flow.append(Paragraph(inline(payload), ST["body"]))
        elif kind == "li":
            flow.append(Paragraph(inline(payload), ST["li"], bulletText="•"))
        elif kind == "code":
            pre = Preformatted(payload, ParagraphStyle(
                "code", fontName="Courier", fontSize=7.6, leading=10,
                textColor=INK, backColor=CODEBG, borderPadding=(6, 6, 6, 6),
                leftIndent=0, spaceBefore=2, spaceAfter=8))
            flow.append(pre)
        elif kind == "hr":
            flow.append(Spacer(1, 5))
            flow.append(Table([[""]], colWidths=[CONTENT_W], rowHeights=[0.6],
                              style=TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.6, LINE)])))
            flow.append(Spacer(1, 5))
        elif kind == "quote":
            inner = story_for_blocks(payload)
            t = Table([[inner]], colWidths=[CONTENT_W])
            t.setStyle(TableStyle([
                ("BACKGROUND", (0, 0), (-1, -1), NOTEBG),
                ("LINEBEFORE", (0, 0), (0, -1), 3, ACCENT),
                ("LEFTPADDING", (0, 0), (-1, -1), 10),
                ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]))
            flow.append(t)
            flow.append(Spacer(1, 8))
        elif kind == "table":
            head, rows, aligns = payload
            flow.append(Spacer(1, 2))
            flow.append(build_table(head, rows, aligns))
            flow.append(Spacer(1, 9))
    return flow


def footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(MARGIN, 11 * mm, "AYANEO Pocket EVO + XREAL One Pro+")
    canvas.drawRightString(PAGE_W - MARGIN, 11 * mm, f"{doc.page}")
    canvas.setStrokeColor(LINE)
    canvas.setLineWidth(0.5)
    canvas.line(MARGIN, 14 * mm, PAGE_W - MARGIN, 14 * mm)
    canvas.restoreState()


def make_pdf(path, title, md):
    doc = BaseDocTemplate(path, pagesize=A4,
                          leftMargin=MARGIN, rightMargin=MARGIN,
                          topMargin=MARGIN, bottomMargin=18 * mm,
                          title=title, author="AYANEO Pocket EVO + XREAL One Pro+ fix",
                          subject="DisplayPort / EDID fix")
    frame = Frame(MARGIN, 18 * mm, CONTENT_W, PAGE_H - MARGIN - 18 * mm, id="f")
    doc.addPageTemplates([PageTemplate(id="p", frames=[frame], onPage=footer)])
    doc.build(story_for(md))


def main():
    made = 0
    combined = []

    for src_name, out_rel, label in DOCS:
        src = os.path.join(SRC_DIR, src_name)
        if not os.path.exists(src):
            print(f"  skip (missing): {src_name}")
            continue
        md = open(src, encoding="utf-8").read()
        out = os.path.join(ROOT, out_rel)
        os.makedirs(os.path.dirname(out), exist_ok=True)
        make_pdf(out, label, md)
        print(f"  {src_name:28s} -> {out_rel:34s} {os.path.getsize(out):>8,} bytes")
        made += 1
        combined.append((label, md))

    # combined document, kept alongside the sources for convenience
    if combined:
        parts = [f"# {label}\n\n{md}" for label, md in combined]
        out = os.path.join(ROOT, "Full Detailed Readme.pdf")
        make_pdf(out, "Full Detailed Readme", "\n\n".join(parts))
        print(f"  {'combined':28s} -> "
              f"{'Full Detailed Readme.pdf':34s} "
              f"{os.path.getsize(out):>8,} bytes")

    print(f"\n{made + 1} PDFs written")


if __name__ == "__main__":
    main()
