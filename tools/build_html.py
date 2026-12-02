#!/usr/bin/env python3
"""Convert the project's Markdown documents to styled, self-contained HTML.

Google Drive shows .md files as raw text, so a shared folder of Markdown is unreadable for
non-technical people. This produces one HTML file per document with real styling — coloured
status markers, zebra-striped tables, code blocks, callouts — that opens in any browser and
can be previewed directly in Drive.

No dependencies. Run from anywhere:

    python tools/build_html.py

Output goes to docs/html/.
"""

import html
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT_DIR = os.path.join(ROOT, "docs", "html")

DOCS = [
    ("README.md", "Overview"),
    ("docs/01-DETAILED-ISSUES.md", "Detailed Issues"),
    ("docs/02-HUMAN-INSTRUCTIONS.md", "Human Instructions"),
    ("docs/03-AI-INSTRUCTIONS.md", "AI Instructions"),
    ("app/README.md", "App Source"),
]

DESCRIPTIONS = {
    "README.md": "Short summary of the three problems and their fixes.",
    "docs/01-DETAILED-ISSUES.md": "Full technical detail: evidence, kernel logs, dead ends.",
    "docs/02-HUMAN-INSTRUCTIONS.md": "Step-by-step for a person applying the fix.",
    "docs/03-AI-INSTRUCTIONS.md": "Step-by-step and constraints for an AI agent.",
    "app/README.md": "The Android app: what it does and why it is safe to install.",
}

CSS = """
:root{
  --fg:#1f2328; --muted:#59636e; --bg:#ffffff; --line:#d1d9e0;
  --accent:#0969da; --code-bg:#f6f8fa; --ok:#1a7f37; --bad:#cf222e;
  --warn:#9a6700; --warn-bg:#fff8c5; --note-bg:#ddf4ff;
}
*{box-sizing:border-box}
body{
  margin:0; padding:0; background:#f6f8fa; color:var(--fg);
  font:16px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
}
.wrap{max-width:900px; margin:0 auto; padding:32px 20px 80px}
.card{background:var(--bg); border:1px solid var(--line); border-radius:12px; padding:36px 40px}
h1,h2,h3,h4{line-height:1.25; margin:1.6em 0 .6em; font-weight:650}
h1{font-size:2em; margin-top:0; padding-bottom:.3em; border-bottom:1px solid var(--line)}
h2{font-size:1.4em; padding-bottom:.25em; border-bottom:1px solid var(--line)}
h3{font-size:1.12em}
p{margin:.7em 0}
a{color:var(--accent); text-decoration:none}
a:hover{text-decoration:underline}
code{
  background:var(--code-bg); padding:.15em .4em; border-radius:5px;
  font:.88em/1.5 ui-monospace,SFMono-Regular,"SF Mono",Menlo,Consolas,monospace;
  border:1px solid var(--line);
}
pre{
  background:var(--code-bg); border:1px solid var(--line); border-radius:8px;
  padding:14px 16px; overflow-x:auto; margin:1em 0;
}
pre code{background:none; border:0; padding:0; font-size:.86em; line-height:1.55}
table{border-collapse:collapse; width:100%; margin:1.2em 0; font-size:.94em}
th,td{border:1px solid var(--line); padding:8px 12px; text-align:left; vertical-align:top}
th{background:var(--code-bg); font-weight:650}
tbody tr:nth-child(even){background:#fbfcfd}
blockquote{
  margin:1.2em 0; padding:12px 18px; border-left:4px solid var(--accent);
  background:var(--note-bg); border-radius:0 8px 8px 0;
}
blockquote p{margin:.35em 0}
blockquote strong{color:#0a3069}
hr{border:0; border-top:1px solid var(--line); margin:2em 0}
ul,ol{margin:.7em 0; padding-left:1.6em}
li{margin:.3em 0}
.nav{font-size:.9em; color:var(--muted); margin-bottom:16px}
.nav a{margin-right:14px}
.ok{color:var(--ok); font-weight:700}
.bad{color:var(--bad); font-weight:700}
.warn{color:var(--warn); font-weight:700}
"""


def slug(text):
    s = re.sub(r"[^\w\s-]", "", text).strip().lower()
    return re.sub(r"[\s]+", "-", s)


def inline(text):
    """Inline markdown -> html. Order matters: escape first."""
    t = html.escape(text)
    # code spans first so their contents are not touched by later rules
    spans = []

    def stash(m):
        spans.append(m.group(1))
        return f"\x00{len(spans) - 1}\x00"

    t = re.sub(r"`([^`]+)`", stash, t)
    t = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', t)
    t = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"<em>\1</em>", t)

    # status markers
    t = t.replace("✓", '<span class="ok">&#10003;</span>')
    t = t.replace("✗", '<span class="bad">&#10007;</span>')
    t = t.replace("⚠️", '<span class="warn">&#9888;</span>')
    t = t.replace("⚠", '<span class="warn">&#9888;</span>')

    for i, code in enumerate(spans):
        t = t.replace(f"\x00{i}\x00", f"<code>{code}</code>")
    return t


def split_row(line):
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def convert(md):
    lines = md.split("\n")
    out = []
    i = 0
    in_list = None
    para = []

    def flush_para():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    def close_list():
        nonlocal in_list
        if in_list:
            out.append(f"</{in_list}>")
            in_list = None

    while i < len(lines):
        line = lines[i]

        # fenced code
        if line.startswith("```"):
            flush_para(); close_list()
            lang = line[3:].strip()
            i += 1
            buf = []
            while i < len(lines) and not lines[i].startswith("```"):
                buf.append(html.escape(lines[i]))
                i += 1
            i += 1
            cls = f' class="language-{lang}"' if lang else ""
            out.append(f"<pre><code{cls}>" + "\n".join(buf) + "</code></pre>")
            continue

        # table
        if line.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:\-|]+\|?\s*$", lines[i + 1]):
            flush_para(); close_list()
            head = split_row(line)
            aligns = []
            for c in split_row(lines[i + 1]):
                if c.startswith(":") and c.endswith(":"):
                    aligns.append("center")
                elif c.startswith(":"):
                    aligns.append("left")
                elif c.endswith(":"):
                    aligns.append("right")
                else:
                    aligns.append("left")
            i += 2
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(split_row(lines[i]))
                i += 1
            t = ["<table><thead><tr>"]
            for n, c in enumerate(head):
                a = aligns[n] if n < len(aligns) else "left"
                t.append(f'<th style="text-align:{a}">{inline(c)}</th>')
            t.append("</tr></thead><tbody>")
            for r in rows:
                t.append("<tr>")
                for n, c in enumerate(r):
                    a = aligns[n] if n < len(aligns) else "left"
                    t.append(f'<td style="text-align:{a}">{inline(c)}</td>')
                t.append("</tr>")
            t.append("</tbody></table>")
            out.append("".join(t))
            continue

        # headings
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush_para(); close_list()
            lvl = len(m.group(1))
            txt = m.group(2)
            out.append(f'<h{lvl} id="{slug(txt)}">{inline(txt)}</h{lvl}>')
            i += 1
            continue

        # hr
        if re.match(r"^\s*(---|\*\*\*|___)\s*$", line):
            flush_para(); close_list()
            out.append("<hr>")
            i += 1
            continue

        # blockquote
        if line.startswith(">"):
            flush_para(); close_list()
            buf = []
            while i < len(lines) and lines[i].startswith(">"):
                buf.append(re.sub(r"^>\s?", "", lines[i]))
                i += 1
            inner = convert("\n".join(buf))
            out.append(f"<blockquote>{inner}</blockquote>")
            continue

        # lists
        m = re.match(r"^\s*[-*]\s+(.*)$", line)
        if m:
            flush_para()
            if in_list != "ul":
                close_list()
                out.append("<ul>")
                in_list = "ul"
            out.append(f"<li>{inline(m.group(1))}</li>")
            i += 1
            continue

        m = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if m:
            flush_para()
            if in_list != "ol":
                close_list()
                out.append("<ol>")
                in_list = "ol"
            out.append(f"<li>{inline(m.group(1))}</li>")
            i += 1
            continue

        # blank
        if not line.strip():
            flush_para(); close_list()
            i += 1
            continue

        para.append(line.strip())
        i += 1

    flush_para()
    close_list()
    return "\n".join(out)


def page(title, body, nav):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="wrap">
<div class="nav">{nav}</div>
<div class="card">
{body}
</div>
</div>
</body>
</html>
"""


def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    links = []
    for path, label in DOCS:
        if os.path.exists(os.path.join(ROOT, path)):
            links.append((path, label))

    def out_name(p):
        """Unique, collision-free name derived from the full relative path."""
        return p.replace("\\", "/").replace("/", "-").replace(".md", "") + ".html"

    nav = " &nbsp;·&nbsp; ".join(
        f'<a href="{out_name(p)}">{html.escape(l)}</a>' for p, l in links
    )

    made = 0
    for path, label in links:
        src = os.path.join(ROOT, path)
        md = open(src, encoding="utf-8").read()
        body = convert(md)
        name = out_name(path)
        out = os.path.join(OUT_DIR, name)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(page(label, body, nav))
        size = os.path.getsize(out)
        print(f"  {path:34s} -> docs/html/{name:34s} {size:>7,} bytes")
        made += 1

    print(f"\n{made} documents written to {OUT_DIR}")

    # landing page
    rows = "".join(
        f'<tr><td><a href="{out_name(p)}">{html.escape(l)}</a></td>'
        f"<td>{html.escape(DESCRIPTIONS.get(p, ''))}</td></tr>"
        for p, l in links
    )
    index = page(
        "AYANEO Pocket EVO + XREAL One Pro+",
        f"""<h1>AYANEO Pocket EVO + XREAL One Pro+</h1>
<p>Fixes for three display defects when using XREAL One Pro+ glasses with an AYANEO
Pocket EVO handheld: a dim mirrored image, the display dying when a charger is connected,
and 3D mode refusing to engage.</p>
<h2>Documents</h2>
<table><thead><tr><th>Document</th><th>Contents</th></tr></thead>
<tbody>{rows}</tbody></table>
<h2>Quick result</h2>
<p>With the fix applied, the glasses run at <strong>1920x1080 @ 60 Hz, 24 bpp, 4 lanes</strong>
while the handheld charges, and 3D mode works at the same time.</p>
<h2>Note</h2>
<p>These HTML files are generated from the Markdown sources by
<code>tools/build_html.py</code>. The Markdown files are the editable originals; these are
for reading.</p>""",
        nav,
    )
    with open(os.path.join(OUT_DIR, "index.html"), "w", encoding="utf-8", newline="\n") as f:
        f.write(index)
    print(f"  landing page -> docs/html/index.html")


if __name__ == "__main__":
    main()
