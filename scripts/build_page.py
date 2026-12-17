"""Build the side-by-side pages of the maḥberot.

Usage: py -3.13 scripts/build_page.py        every maḥberet of data/titles.json, then the contents (build_index.py)
       py -3.13 scripts/build_page.py 2      one maḥberet, with its title and subtitle from data/titles.json
       py -3.13 scripts/build_page.py 2 "The Second Maḥberet" "Tamar and Beriah"
                                             one maḥberet with a new title and subtitle (written to data/titles.json)

Inputs (in data/):
  mahberet-NN.he.json     from extract_hebrew.py
  mahberet-NN.en.txt      one English line for each Hebrew line; a blank line
                          between blocks; directives: @prose @saying @verse @gap
  mahberet-NN.notes.json  notes for the marks "⚠n"
Output: docs/mahberet-NN.html
The script stops if the English and Hebrew block or line counts do not agree.
"""
import html
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parent.parent
from oskit import oslib  # noqa: E402  # the shared build kit (openseforim/kit, module oskit.oslib)
TITLES = ROOT / "data" / "titles.json"   # number -> [English title, subtitle]; the pages are built from it


def read_english(path: Path):
    """Return a list of (kind, gap_before, [lines])."""
    blocks, kind, gap, cur = [], "prose", False, []

    def flush():
        nonlocal cur, gap
        if cur:
            blocks.append((kind, gap, cur))
            cur, gap = [], False

    for raw in path.read_text(encoding="utf-8").split("\n"):
        line = raw.strip()
        if not line:
            flush()
        elif line == "@gap":
            flush()
            gap = True
        elif line.startswith("@"):
            flush()
            kind = line[1:]
        else:
            cur.append(line)
    flush()
    return blocks


def fmt_en(text: str) -> str:
    return oslib.fmt_warn(oslib.fmt_ref(text))


def page(num: int, title: str, subtitle: str) -> None:
    stem = f"mahberet-{num:02d}"
    he = json.loads((ROOT / "data" / f"{stem}.he.json").read_text(encoding="utf-8"))
    en = read_english(ROOT / "data" / f"{stem}.en.txt")
    notes = json.loads((ROOT / "data" / f"{stem}.notes.json").read_text(encoding="utf-8"))

    hb = he["blocks"]
    if oslib.count_check(hb, [x[2] for x in en]):
        sys.exit("alignment errors; no page written")

    rows, line_no, saying_no = [], 0, 0
    for h, (kind, gap, e) in zip(hb, en):
        cls = f"blk {kind}" + (" gap" if gap else "")
        label = ""
        if kind == "saying":
            saying_no += 1
            label = f'<span class="sn">{saying_no}</span>'
        rows.append(f'<section class="{cls}">{label}')
        for hl, el in zip(h, e):
            line_no += 1
            # a section heading inside a maḥberet (28: "# הַתֹּפֶת", "# הָעֵדֶן") keeps its mark in the data files;
            # the page shows the words without it
            hl, el = (x[2:] if x.startswith("# ") else x for x in (hl, el))
            rows.append(
                f'<div class="row" id="l{line_no}"><a class="ln" href="#l{line_no}">{line_no}</a>'
                f'<p class="en">{fmt_en(el)}</p>'
                f'<p class="he" lang="he" dir="rtl">{html.escape(hl, quote=False)}</p></div>'
            )
        rows.append("</section>")

    note_rows = oslib.warn_rows(notes)

    # a maḥberet has a page when it is in data/titles.json (not when its file exists: CI builds from an empty docs/)
    built = set(json.loads(TITLES.read_text(encoding="utf-8")))
    done = lambda k: k == num or str(k) in built
    prev = f'<a href="mahberet-{num - 1:02d}.html" rel="prev">← Maḥberet {num - 1}</a>' if num > 1 and done(num - 1) else ""
    nxt = f'<a href="mahberet-{num + 1:02d}.html" rel="next">Maḥberet {num + 1} →</a>' if num < 28 and done(num + 1) else ""
    pn = f'<span class="pn">{prev}{nxt}</span>' if prev or nxt else ""
    mt_note = ""
    if (ROOT / "data" / "mt" / f"m{num:02d}.titles.json").exists():
        mt_note = ("\n<p class=\"meta\"><b>English:</b> machine translation by Gemini 4 Argon (Google, via OpenRouter), "
                   "December 2026, close and literal, directed and checked by Ezra Brand; the Bible references were "
                   "compared automatically with the Hebrew text of the verse. Not yet reviewed line by line.</p>")
    page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(title)} — Immanuel of Rome, Maḥberot</title>
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Noto+Serif+Hebrew:wght@400;600&display=swap" rel="stylesheet">
<link rel="stylesheet" href="style.css">
<link rel="stylesheet" href="/assets/os.css">
<script src="/assets/os.js" defer></script>
</head>
<body>
<header class="chapter">
<nav class="crumb" aria-label="Maḥberot"><span><a href="index.html">All maḥberot</a> · Maḥberet {num}</span>{pn}</nav>
<p class="title-he" lang="he" dir="rtl">{html.escape(he["title"])}</p>
<h1>{html.escape(title)}</h1>
<p class="sub">{html.escape(subtitle)}</p>
<p class="meta source">Hebrew text: <a href="https://benyehuda.org/read/36886#heading-{num}">Project Ben-Yehuda (this maḥberet)</a>, from the edition of Dov Yarden (1957).</p>
<details class="about"><summary>About this text</summary>
<p class="meta">{line_no} lines. One row is one rhyme unit of the Hebrew rhymed prose, or one line of verse.
References in <span class="ref">[gray brackets]</span> are the translator's identifications.
<a class="warn" href="#notes">⚠</a> marks an uncertain rendering.
Each line number is a link to that line.</p>{mt_note}
</details>
</header>
<main>
{chr(10).join(rows)}
</main>
<footer id="notes">
<h2>Uncertain renderings</h2>
<ul class="notes">
{note_rows}
</ul>
<nav class="crumb foot" aria-label="Maḥberot"><span><a href="index.html">All maḥberot</a></span>{pn}</nav>
</footer>
</body>
</html>
"""
    out = ROOT / "docs" / f"{stem}.html"
    out.parent.mkdir(exist_ok=True)
    out.write_text(page, encoding="utf-8")
    print(f"wrote {out}: {len(hb)} blocks, {line_no} lines, {saying_no} sayings")


def main() -> None:
    titles = json.loads(TITLES.read_text(encoding="utf-8"))
    if len(sys.argv) > 3:      # a new or changed title: keep it, so that the build of all pages gives the same page
        titles[str(int(sys.argv[1]))] = [sys.argv[2], sys.argv[3]]
        ordered = {k: titles[k] for k in sorted(titles, key=int)}
        TITLES.write_text(json.dumps(ordered, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    nums = [int(sys.argv[1])] if len(sys.argv) > 1 else sorted(map(int, titles))
    for n in nums:
        page(n, *titles[str(n)])
    if len(sys.argv) == 1:     # the build of the whole reader: the contents of the home page too
        import build_index
        build_index.main()
    oslib.postbuild("immanuel", ROOT / "docs")   # head tags, footer, downloads


if __name__ == "__main__":
    main()
