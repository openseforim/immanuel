"""For each "none" (or "no verse") reference of the reference check, look for the verse that the Hebrew line really
uses (no network, no cost).

  py -3.13 scripts/suggest_refs.py 3 4 ...     -> data/refcheck/suggest-NN.tsv

The whole Tanakh on disk is indexed by word skeleton (the same stems as check_refs.py). For a row, the candidates are
the verses that share the most stems with the Hebrew line; a run of two words in the same order counts double. The
output gives the model's reference, the best candidates and the English line, for a decision by hand:
keep / delete / replace (see data/ref-review.tsv, applied by mt_argon.py assemble)."""
import csv
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import check_refs as C  # noqa: E402

ABBR = {}
for a, full in C.BOOK.items():
    ABBR.setdefault(full, a)
_index = None


def index():
    """stem -> set of (book, c, v); and (book, c, v) -> list of stems in order."""
    global _index
    if _index is None:
        by, seq = defaultdict(set), {}
        for full, ab in ABBR.items():
            p = C.TANAKH / f"{full}.json"
            if not p.exists():
                continue
            for ci, ch in enumerate(json.loads(p.read_text(encoding="utf-8"))["text"]):
                for vi, vt in enumerate(ch):
                    st = [C.stem(w) for w in C.words(vt) if len(C.strip_prefix(w)) >= 2]
                    seq[(ab, ci + 1, vi + 1)] = st
                    for s in st:
                        by[s].add((ab, ci + 1, vi + 1))
        _index = (by, seq)
    return _index


def candidates(line, top=3):
    by, seq = index()
    st = [C.stem(w) for w in C.words(line) if len(C.strip_prefix(w)) >= 2]
    n = Counter()
    for s in set(st):
        if len(by[s]) < 2500:            # a stem in thousands of verses says nothing
            for k in by[s]:
                n[k] += 1
    pairs = set(zip(st, st[1:]))
    out = []
    for k, c in n.most_common(60):
        v = seq[k]
        run = sum(1 for p in zip(v, v[1:]) if p in pairs)
        out.append((c + 2 * run, c, run, k))
    out.sort(key=lambda x: (-x[0], x[3]))
    return [x for x in out[:top] if x[1] >= 2 or x[2] >= 1]


def suggest(n):
    he = json.loads((ROOT / "data" / f"mahberet-{n:02d}.he.json").read_text(encoding="utf-8"))
    hel = [s for b in he["blocks"] for s in b]
    enl = [l.strip() for l in (ROOT / "data" / f"mahberet-{n:02d}.en.txt").read_text(encoding="utf-8").splitlines()
           if l.strip() and not l.strip().startswith("@")]
    src = ROOT / "data" / "refcheck" / f"mahberet-{n:02d}.tsv"
    rows = [r for r in csv.DictReader(open(src, encoding="utf-8-sig"), delimiter="\t")
            if r["class"] in ("none", "no verse", "bad book")]
    out = ROOT / "data" / "refcheck" / f"suggest-{n:02d}.tsv"
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["mahberet", "line", "reference", "class", "candidates (score: shared stems + 2 x word pairs)",
                    "Hebrew line", "English line", "verse of the reference"])
        for r in rows:
            i = int(r["line"]) - 1
            cs = candidates(hel[i])
            w.writerow([n, r["line"], r["reference"], r["class"],
                        "; ".join(f"{k[0]} {k[1]}:{k[2]} ({s})" for s, _, _, k in cs),
                        C.re.sub(r"[֑-ׇ]", "", hel[i]), enl[i], r["verse"]])
    print(f"maḥberet {n}: {len(rows)} rows -> {out.name}")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        suggest(int(a))
