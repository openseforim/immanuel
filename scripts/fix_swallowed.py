"""Rebuild pieces whose answer was damaged by the old quote repair (05-Dec-2026): a trailing comma ("...",]}) made the
parser escape a real string end, so JSON text ended up inside English lines. Re-serialize the saved answer, put the
swallowed JSON text back as JSON (unescaped), and parse again with the fixed parser. Writes only if check() passes.

  py -3.13 scripts/fix_swallowed.py m09-1 m13-1 ...   (no API call)"""
import json
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, str(Path(__file__).resolve().parent))
names = sys.argv[1:]
sys.argv = sys.argv[:1]
import mt_argon as M  # noqa: E402

JUNK = re.compile(r'\n|"(?:b|kind|en)"\s*:|\]\s*\}|^\s*en"\s*:')
for nm in names:
    n, k = int(nm[1:3]), int(nm.split("-")[1]) - 1
    p = M.MT / f"{nm}.argon.json"
    a = json.loads(p.read_text(encoding="utf-8"))
    body = {key: a[key] for key in ("title_en", "short_en", "blocks", "notes") if key in a}
    fixed = 0
    for bl in body["blocks"]:
        for i, s in enumerate(bl["en"]):
            if JUNK.search(s):
                s2 = re.sub(r'",?\s*\]\s*\}.*$', "", s, flags=re.S)        # tail: ...her",]}, {"b": 9, "kind": "verse
                s2 = re.sub(r'^\s*en"\s*:\s*\[\s*"', "", s2)                 # head: en": ["and I give thanks
                bl["en"][i] = s2.strip()
                fixed += 1
    print(nm, "strings cleaned:", fixed)
    d = body
    d = M.regroup(n, k, d) if d else d
    bad = M.check(n, k, d) if d else ["no JSON"]
    if bad:
        print(nm, "NOT fixed:", bad[:3])
        continue
    meta = {key: a[key] for key in ("model", "effort", "seconds", "cost", "usage") if key in a}
    p.write_text(json.dumps({**meta, "repaired": "trailing-comma rebuild 05-Dec-2026", **d}, ensure_ascii=False,
                            indent=1), encoding="utf-8")
    print(nm, "fixed:", len(d["blocks"]), "blocks")
