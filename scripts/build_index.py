"""Rewrite the contents block of docs/index.html (between <!--toc--> and <!--/toc-->) in the shared layout
(openseforim-site/tools/toc.py). Add a line to MAHBEROT when a maḥberet is translated, then run:

  py -3.13 -I scripts/build_index.py
"""
import re
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent / "openseforim-site" / "tools"))
import toc  # noqa: E402

# number: short title (HTML); the full subject is on each maḥberet's page
MAHBEROT = {
    1: "The poet ruined by standing surety, and welcomed by the Prince",
    2: "Tamar and Beriah: in praise of a beautiful woman, and against an ugly one",
}


def main():
    import json
    for p in sorted((ROOT / "data" / "mt").glob("m[0-9][0-9].titles.json")):   # machine-translated maḥberot
        n = int(p.name[1:3])
        if n not in MAHBEROT and (ROOT / "docs" / f"mahberet-{n:02d}.html").exists():
            MAHBEROT[n] = json.loads(p.read_text(encoding="utf-8")).get("short_en") or f"Maḥberet {n}"
    items =[{"href": f"mahberet-{n:02d}.html", "n": n, "title": t} for n, t in sorted(MAHBEROT.items())]
    block = toc.render([{"title": None, "sections": [{"label": "", "items": items}]}],
                       note=(f"Not yet translated: maḥberot {', '.join(str(n) for n in range(1, 29) if n not in MAHBEROT)}."
                             if len(MAHBEROT) < 28 else ""))
    idx = ROOT / "docs" / "index.html"
    t = idx.read_text(encoding="utf-8")
    t, n = re.subn(r"<!--toc-->.*?<!--/toc-->", lambda m: f"<!--toc-->\n{block}\n<!--/toc-->", t, flags=re.S)
    assert n == 1, "no <!--toc--> block in docs/index.html"
    idx.write_text(t, encoding="utf-8")
    print(f"docs/index.html: {len(items)} maḥberot")


if __name__ == "__main__":
    main()
    import subprocess
    tool = ROOT.parent / "openseforim-site" / "tools" / "postbuild.py"
    subprocess.run([sys.executable, str(tool), "immanuel", str(ROOT / "docs")], check=True)
