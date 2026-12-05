"""Check the Bible references of a maḥberet against the Sefaria Tanakh on disk (no network, no cost).

  py -3.13 scripts/check_refs.py 3 4 ...      -> data/refcheck/mahberet-NN.tsv and a summary

Each English line is paired with its Hebrew line (same order). For each [Book c:v] the verse is compared with the
Hebrew of that line and the lines next to it, without vowels: "strong" = two words in a row of the verse, or three
shared words; "weak" = two shared words; "none" = less (read by hand: a one-word allusion can be right); "no verse" =
the address does not exist (wrong reference). Rabbinic references ([b. ...], [m. ...]) are listed as "not checked"."""
import csv
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
TANAKH = ROOT.parent / "corpora" / "sefaria" / "Tanakh"
BOOK = {"Gen": "Genesis", "Exod": "Exodus", "Lev": "Leviticus", "Num": "Numbers", "Deut": "Deuteronomy",
        "Josh": "Joshua", "Judg": "Judges", "1 Sam": "I Samuel", "2 Sam": "II Samuel", "1 Kings": "I Kings",
        "2 Kings": "II Kings", "Isa": "Isaiah", "Jer": "Jeremiah", "Ezek": "Ezekiel", "Hos": "Hosea", "Joel": "Joel",
        "Amos": "Amos", "Obad": "Obadiah", "Jonah": "Jonah", "Mic": "Micah", "Nah": "Nahum", "Hab": "Habakkuk",
        "Zeph": "Zephaniah", "Hag": "Haggai", "Zech": "Zechariah", "Mal": "Malachi", "Ps": "Psalms",
        "Prov": "Proverbs", "Job": "Job", "Song": "Song of Songs", "Ruth": "Ruth", "Lam": "Lamentations",
        "Eccl": "Ecclesiastes", "Esth": "Esther", "Dan": "Daniel", "Ezra": "Ezra", "Neh": "Nehemiah",
        "1 Chr": "I Chronicles", "2 Chr": "II Chronicles", "1 Kgs": "I Kings", "2 Kgs": "II Kings"}
REF = re.compile(r"\[((?:[12] )?[A-Z][a-z]+) (\d+):(\d+)(?:[-–]\d+)?\]")
RAB = re.compile(r"\[([bmy]\. [^\]]+)\]")
_cache = {}


def words(s):
    s = re.sub(r"<[^>]+>|&[a-z]+;", " ", s)
    s = re.sub(r"[֑-ֽֿ-ׇ]", "", s.replace("־", " "))
    return [w for w in re.sub(r"[^א-ת ]", " ", s).split() if len(w) > 1]


def verse(book, c, v):
    if book not in _cache:
        p = TANAKH / f"{BOOK[book]}.json"
        _cache[book] = json.loads(p.read_text(encoding="utf-8"))["text"] if p.exists() else None
    t = _cache[book]
    try:
        return t[c - 1][v - 1] if t and c >= 1 and v >= 1 else None
    except IndexError:
        return None


def strip_prefix(w):
    """Compare skeletons: no prefix letters, no vowel letters ו and י after the first letter, final forms plain."""
    w = re.sub(r"^[והבכלמש]{1,2}(?=\S{3,})", "", w)
    w = w[:1] + re.sub("[וי]", "", w[1:])
    return w.translate(str.maketrans("ךםןףץ", "כמנפצ"))


def stem(w):
    s = strip_prefix(w)
    return s[:3] if len(s) >= 3 else s


def score(vw, hw):
    """Shared stems (first three letters of the skeleton, words of 2+ letters): 2+ = strong, 1 = weak, 0 = none."""
    vs = {stem(w) for w in vw if len(strip_prefix(w)) >= 2}
    shared = {stem(w) for w in hw if len(strip_prefix(w)) >= 2} & vs
    return "strong" if len(shared) >= 2 else "weak" if len(shared) == 1 else "none", len(shared)


def check(n):
    he = json.loads((ROOT / "data" / f"mahberet-{n:02d}.he.json").read_text(encoding="utf-8"))
    hel = [s for b in he["blocks"] for s in b]
    enl = [l.strip() for l in (ROOT / "data" / f"mahberet-{n:02d}.en.txt").read_text(encoding="utf-8").splitlines()
           if l.strip() and not l.strip().startswith("@")]
    if len(hel) != len(enl):
        sys.exit(f"maḥberet {n}: {len(hel)} Hebrew lines, {len(enl)} English lines")
    rows = []
    for i, en in enumerate(enl):
        near = hel[max(0, i - 1):i + 2]
        for m in REF.finditer(en):
            book, c, v = m.group(1), int(m.group(2)), int(m.group(3))
            if book not in BOOK:
                rows.append((i + 1, m.group(0), "bad book", 0, hel[i], ""))
                continue
            vt = verse(book, c, v)
            if vt is None:
                rows.append((i + 1, m.group(0), "no verse", 0, hel[i], ""))
                continue
            cls, k = score(words(vt), words(" ".join(near)))
            rows.append((i + 1, m.group(0), cls, k, re.sub(r"[֑-ׇ]", "", hel[i]), " ".join(words(vt))))
        for m in RAB.finditer(en):
            rows.append((i + 1, m.group(0), "not checked", 0, re.sub(r"[֑-ׇ]", "", hel[i]), ""))
    out = ROOT / "data" / "refcheck"
    out.mkdir(exist_ok=True)
    with open(out / f"mahberet-{n:02d}.tsv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f, delimiter="\t")
        w.writerow(["line", "reference", "class", "shared words", "Hebrew line", "verse"])
        w.writerows(rows)
    from collections import Counter
    c = Counter(r[2] for r in rows)
    print(f"maḥberet {n}: {len(rows)} references: " + ", ".join(f"{k} {v}" for k, v in c.most_common()))
    return rows


if __name__ == "__main__":
    for a in sys.argv[1:]:
        check(int(a))
