"""Assemble, check and build the machine-translated maḥberot whose pieces are all done (05-Dec-2026).

  py -3.13 scripts/publish_mt.py 3 4 5 ...     (a maḥberet with a missing piece is skipped)
  py -3.13 scripts/publish_mt.py all           (every maḥberet 3-28 that is ready)

For each: mt_argon.py assemble, check_refs.py (data/refcheck), build_page.py with the English title and the short
subject from the run; then build_index.py once. Prints the reference-check summary."""
import json
import subprocess
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import mt_argon as M  # noqa: E402

args = sys.argv[1:]
nums = list(range(3, 29)) if args == ["all"] else [int(a) for a in args]
built = []
for n in nums:
    ps = M.pieces(n)
    if not all((M.MT / f"{M.name(n, k)}.argon.json").exists() for k in range(len(ps))):
        print(f"maḥberet {n}: not all {len(ps)} pieces done; skipped")
        continue
    M.assemble(n)
    t = json.loads((M.MT / f"m{n:02d}.titles.json").read_text(encoding="utf-8"))
    title = f"The {M.ORD[n]} Maḥberet"
    sub = (t.get("title_en") or "").split(":", 1)[1].strip() if ":" in (t.get("title_en") or "") else ""
    sub = (sub or t.get("short_en") or "").strip().strip("[]").rstrip(".")     # no brackets, no full stop
    subprocess.run([sys.executable, str(ROOT / "scripts" / "check_refs.py"), str(n)], check=True)
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "build_page.py"), str(n), title, sub],
                       capture_output=True, text=True, encoding="utf-8")
    print((r.stdout or "").strip().splitlines()[0] if r.stdout else "", (r.stderr or "").strip()[-300:])
    if r.returncode == 0:
        built.append(n)
if built:
    subprocess.run([sys.executable, str(ROOT / "scripts" / "build_index.py")], check=True)
print("built:", built)
