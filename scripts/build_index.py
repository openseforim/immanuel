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
    items = [{"href": f"mahberet-{n:02d}.html", "n": n, "title": t} for n, t in sorted(MAHBEROT.items())]
    block = toc.render([{"title": None, "sections": [{"label": "", "items": items}]}],
                       note=f"Maḥberot {max(MAHBEROT) + 1}–28 are not yet translated.")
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
