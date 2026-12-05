"""Machine translation of Immanuel's Maḥberot with Gemini 4 Argon on OpenRouter, line by line (05-Dec-2026).

  py -3.13 scripts/mt_argon.py partition 21 ...     -> data/mt/partition.json: the block ranges of each piece, saved
                                                       once and never recomputed (3-20: 16,000 letters, frozen)
  py -3.13 scripts/mt_argon.py check 3 ...          -> the saved answers against the present checks (no API call)
  py -3.13 scripts/mt_argon.py prep 3 ...           -> data/mt/mNN-K.prompt.txt (no API call)
  py -3.13 scripts/mt_argon.py run 3 4 ... [--workers=3] [--budget=20]
                                                    -> data/mt/mNN-K.argon.json, one call per piece; a piece that
                                                       exists is skipped; stops starting pieces when the money spent
                                                       on all pieces in data/mt reaches --budget (dollars)
  py -3.13 scripts/mt_argon.py assemble 3 ...       -> data/mahberet-NN.en.txt + .notes.json (all pieces must exist)
  py -3.13 scripts/mt_argon.py cost                 -> money spent so far

The model returns, for every block of the piece, exactly one English line for each Hebrew line, so the page builder
(build_page.py) can set them side by side. Style (owner's choice, 05-Dec-2026): close, literal, academic English; no
rhyme. Key: OPENROUTER_KEY_FILE, default ..\\..\\openseforim-key.txt. Run the paid calls in the owner's terminal
(Python HTTP is blocked in the agent's shell)."""
import json
import os
import re
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MT = DATA / "mt"
DUMP = ROOT / "source" / "m36886.txt"
KEY_FILE = Path(os.environ.get("OPENROUTER_KEY_FILE", ROOT.parent / "openseforim-key.txt"))
MODEL, EFFORT = "google/gemini-4-argon", "medium"
PIECE_LETTERS = 5000       # Hebrew letters (no vowels) per call for a NEW partition, cut at block boundaries
OLD_PIECE_LETTERS = 16000  # the size used for maḥberot 3-20 (05-Dec-2026); their boundaries are frozen
PARTITION = MT / "partition.json"   # maḥberet -> [[first block, last block], ...] (0-based); never recomputed
CONTEXT_LINES = 3          # Hebrew lines of the previous piece shown as context (no output for them)
MAX_TOKENS = 24000         # OpenRouter reserves credit for max_tokens; a 5,000-letter piece needs about 7,000
LOOSE = "--loose" in sys.argv       # do not require a provider that supports the JSON schema
WORKERS = next((int(a[10:]) for a in sys.argv if a.startswith("--workers=")), 1)
BUDGET = next((float(a[9:]) for a in sys.argv if a.startswith("--budget=")), 20.0)
NIQQUD = re.compile(r"[֑-ׇ]")
KINDS = ("prose", "verse", "saying")

PROMPT = """You translate medieval Hebrew into English for Open Seforim, a study edition that shows the Hebrew and the
English side by side, line by line.

The text: Immanuel of Rome (about 1261 - about 1335), Maḥberot, the {nth} maḥberet ({title}), in the edition of Dov
Yarden (1957), fully vocalized. It is rhymed prose (melitsah) with poems set into it, built almost entirely of
biblical and rabbinic phrases used in new senses, with puns and double meanings.
{edges}
The input is divided into blocks (B12) and lines (12.3). A line is one rhyme unit of the prose, or one line of a poem.

Rules:
- Give EXACTLY one English line for each Hebrew line, in the same order: a block of 7 Hebrew lines gets a list of 7
  English strings. Never join or split lines, never leave a line out. Where the syntax runs over a line break,
  divide the English at the same point as well as you can.
- Style: close, literal and academic. Follow the Hebrew wording and word order as far as English allows. Do not
  rhyme, do not add images or flourishes, do not smooth away difficulties. Plain modern English; keep the speaker's
  voice and the dialogue.
- Names: Immanuel; the Prince (השר); Time (הזמן) as a figure. Keep other names in plain transliteration.
- Biblical and rabbinic phrases: after a line that clearly uses a verse or a rabbinic passage, add its reference in
  square brackets at the end of the line, e.g. "See now, I have taken it upon me to speak [Gen 18:27]". Only when
  the Hebrew uses the words of that verse; never "cf.", never a guess. Formats: [Gen 18:27], [1 Sam 2:3], [Ps 76:2],
  [Song 2:1]; Mishnah [m. Avot 2:10]; Babylonian Talmud [b. Shabbat 22b]. Bible book abbreviations: Gen Exod Lev Num
  Deut Josh Judg 1 Sam 2 Sam 1 Kings 2 Kings Isa Jer Ezek Hos Joel Amos Obad Jonah Mic Nah Hab Zeph Hag Zech Mal Ps
  Prov Job Song Ruth Lam Eccl Esth Dan Ezra Neh 1 Chr 2 Chr.
- Where the sense is uncertain, or a pun carries two senses that the English cannot both keep, put ⚠ and a number
  (⚠1, ⚠2, ...) at the end of that English line and explain in "notes": quote the Hebrew words (without vowels),
  then say briefly what the other reading is. Keep notes short and factual.
- For each block say what it is: "prose" (rhymed prose), "verse" (a poem; each line one line of the poem) or
  "saying" (a short set saying or inscription).
{titles}
Return ONLY a JSON object:
{{{title_key}"blocks": [{{"b": 12, "kind": "prose", "en": ["12.1 English of 12.1", "12.2 English of 12.2", ...]}}, ...],
 "notes": [{{"n": 1, "he": "the Hebrew words", "note": "the note"}}, ...]}}
Begin every English line with the id of its Hebrew line and one space, as in the input ("12.1 ..."). Give every
line id of the input exactly once, in the order of the input. "notes" is an empty list when there is no ⚠.
Compact JSON: no line breaks and no indentation.

The Hebrew text:
{text}"""

TITLES = """- Also give "title_en": the English of the heading ({heading}), and "short_en": a short English description of
  the whole maḥberet's subject for a table of contents (6-14 words, from the opening of the text).
"""
ORD = ["", "First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth", "Eleventh",
       "Twelfth", "Thirteenth", "Fourteenth", "Fifteenth", "Sixteenth", "Seventeenth", "Eighteenth", "Nineteenth",
       "Twentieth", "Twenty-First", "Twenty-Second", "Twenty-Third", "Twenty-Fourth", "Twenty-Fifth", "Twenty-Sixth",
       "Twenty-Seventh", "Twenty-Eighth"]


def letters(s):
    return len(re.findall(r"[א-ת]", NIQQUD.sub("", s)))


def hebrew(n):
    p = DATA / f"mahberet-{n:02d}.he.json"
    if not p.exists():
        subprocess.run([sys.executable, str(ROOT / "scripts" / "extract_hebrew.py"), str(DUMP), str(n), str(p)],
                       check=True, capture_output=True)
    return json.loads(p.read_text(encoding="utf-8"))


_partition = None


def pieces(n):
    """Lists of block indexes (0-based) of each piece, from the saved partition (data/mt/partition.json). The
    boundaries are data, not a result of the present PIECE_LETTERS: the answer files are named by piece number, so
    a new size must never move the pieces of a maḥberet that has answers."""
    global _partition
    if _partition is None:
        _partition = json.loads(PARTITION.read_text(encoding="utf-8")) if PARTITION.exists() else {}
    if str(n) not in _partition:
        sys.exit(f"maḥberet {n} has no saved partition: run  py -3.13 scripts/mt_argon.py partition {n}")
    return [list(range(a, b + 1)) for a, b in _partition[str(n)]]


def make_partition(nums):
    """Save the piece boundaries of maḥberot that have none yet. A maḥberet with answer files keeps the old size
    (and the answers must fit it); a maḥberet without answers gets PIECE_LETTERS. A saved entry is never changed."""
    global _partition
    part = json.loads(PARTITION.read_text(encoding="utf-8")) if PARTITION.exists() else {}
    for n in nums:
        if str(n) in part:
            print(f"maḥberet {n}: partition kept ({len(part[str(n)])} pieces)")
            continue
        old = sorted(MT.glob(f"m{n:02d}-*.argon.json"))
        ps = cut(n, OLD_PIECE_LETTERS if old else PIECE_LETTERS)
        if old:
            for k, idx in enumerate(ps):
                d = json.loads((MT / f"{name(n, k)}.argon.json").read_text(encoding="utf-8"))
                if [int(b["b"]) for b in d["blocks"]] != [i + 1 for i in idx]:
                    sys.exit(f"{name(n, k)}: the saved answer does not fit the {OLD_PIECE_LETTERS}-letter partition")
            if len(old) != len(ps):
                sys.exit(f"maḥberet {n}: {len(old)} answer files for {len(ps)} pieces")
        part[str(n)] = [[idx[0], idx[-1]] for idx in ps]
        he = hebrew(n)
        sizes = [sum(letters(x) for i in idx for x in he["blocks"][i]) for idx in ps]
        print(f"maḥberet {n}: {len(ps)} pieces ({'frozen, answers fit' if old else 'new'}); letters per piece: "
              f"largest {max(sizes)}, mean {sum(sizes) // len(sizes)}, total {sum(sizes)}")
    PARTITION.write_text(json.dumps(part, indent=0).replace("\n", " ").replace("] ,", "],").replace('], "', '],\n"')
                         + "\n", encoding="utf-8")
    _partition = part


def cut(n, size):
    """Lists of block indexes (0-based), each piece at most `size` letters (a longer block stands alone)."""
    he = hebrew(n)
    out, cur, size_now = [], [], 0
    for i, b in enumerate(he["blocks"]):
        L = sum(letters(s) for s in b)
        if cur and size_now + L > size:
            out.append(cur)
            cur, size_now = [], 0
        cur.append(i)
        size_now += L
    if cur:
        out.append(cur)
    return out


def name(n, k):
    return f"m{n:02d}-{k + 1}"


def prompt(n, k):
    he, ps = hebrew(n), pieces(n)
    idx = ps[k]
    text = []
    if k > 0 and CONTEXT_LINES:
        prev = [x for i in ps[k - 1] for x in he["blocks"][i]][-CONTEXT_LINES:]
        text += ["Context only: the last lines of the previous piece. Do not translate them; give no output for "
                 "them.", *prev, "", "Translate from here:"]
    for i in idx:
        b = he["blocks"][i]
        text.append(f"B{i + 1} ({len(b)} lines)")
        text += [f"{i + 1}.{j + 1} {s}" for j, s in enumerate(b)]
    edges = []
    if k > 0:
        edges.append("This piece continues the maḥberet from the previous piece.")
    if k < len(ps) - 1:
        edges.append("The maḥberet continues after this piece.")
    heading = NIQQUD.sub("", he["title"]).strip()
    first = k == 0
    return PROMPT.format(nth=ORD[n].lower(), title=heading, edges=("\n" + " ".join(edges) + "\n") if edges else "",
                         titles=TITLES.format(heading=heading) if first else "",
                         title_key='"title_en": "...", "short_en": "...", ' if first else "", text="\n".join(text))


def _balance(c):
    """Outside strings, replace a closing bracket that does not match the open one (notes closed with "]", m09-1)
    and add the closing brackets that are missing at the end (m07-1)."""
    out, stack, ins, esc = [], [], False, False
    for ch in c:
        if ins:
            esc = (ch == "\\") and not esc
            if ch == '"' and not esc:
                ins = False
            out.append(ch)
            continue
        if ch == '"':
            ins = True
        elif ch in "{[":
            stack.append("}" if ch == "{" else "]")
        elif ch in "}]":
            if not stack:
                continue
            ch = stack.pop()
            while out and out[-1].isspace():
                out.pop()
            if out and out[-1] == ",":     # trailing comma: "...",]} (m09-1, m13-1, m18-1, m19-2, m20-2)
                out.pop()
        out.append(ch)
    return "".join(out) + "".join(reversed(stack))


def _loads_repaired(c):
    """json.loads, repairing unescaped double quotes inside strings (Hebrew acronyms such as ר"ל, or English
    quotation marks): at each decode error, escape the last unescaped quote before the error position."""
    c = re.sub(r'(?<=[א-ת])"(?=[א-ת])', r'\\"', c)          # ר"ל, רז"ל, משב"ג
    try:
        return json.loads(_balance(c), strict=False)
    except json.JSONDecodeError:
        pass
    for _ in range(300):
        try:
            return json.loads(c, strict=False)
        except json.JSONDecodeError as e:
            q = c.rfind('"', 0, e.pos)
            while q > 0 and c[q - 1] == "\\":
                q = c.rfind('"', 0, q - 1)
            if q <= 0:
                return None
            c = c[:q] + '\\"' + c[q + 1:]
    return None


def parse(text):
    cands = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.S)[::-1] + re.findall(r"\{.*\}", text, re.S)
    whole = re.sub(r"\s*```\s*$", "", re.sub(r"^\s*```(?:json)?\s*", "", text.strip()))
    if whole.startswith("{"):    # the model sometimes leaves out the last closing brace (m07-1, 05-Dec-2026)
        cands += [whole + "}", whole + "}}", whole + "]}"]
    for c in cands:
        try:
            d = json.loads(c)
        except Exception:
            d = _loads_repaired(c)
        if isinstance(d, dict) and isinstance(d.get("blocks"), list):
            return d
    return {}


def regroup(n, k, d):
    """Repair a local merge or split of blocks: the model sometimes puts two one-line blocks into one block (B138
    gets 2 lines, B139 missing). Over a run of at most 4 consecutive blocks whose line counts are wrong but whose
    total is right, hand the English lines out again in order. Lines are never moved further than that run."""
    he, idx = hebrew(n), pieces(n)[k]
    got = {int(b.get("b", 0)): b for b in d.get("blocks", []) if isinstance(b, dict)}
    i = 0
    while i < len(idx):
        b0 = idx[i] + 1
        if b0 in got and len(got[b0].get("en", [])) == len(he["blocks"][idx[i]]):
            i += 1
            continue
        want = have = 0
        for j in range(i, min(i + 4, len(idx))):
            want += len(he["blocks"][idx[j]])
            have += len(got.get(idx[j] + 1, {}).get("en", []))
            if j > i and want == have:
                lines = [s for t in range(i, j + 1) for s in got.get(idx[t] + 1, {}).get("en", [])]
                kind = next(got[idx[t] + 1].get("kind") for t in range(i, j + 1) if idx[t] + 1 in got)
                for t in range(i, j + 1):
                    m = len(he["blocks"][idx[t]])
                    got[idx[t] + 1] = {"b": idx[t] + 1, "kind": got.get(idx[t] + 1, {}).get("kind", kind),
                                       "en": lines[:m]}
                    lines = lines[m:]
                d.setdefault("regrouped", []).append(f"B{b0}-B{idx[j] + 1}")
                i = j
                break
        i += 1
    for i in idx:     # a one-line Hebrew block with 2-3 English lines and no neighbour to share them: join (m16-1)
        b = got.get(i + 1)
        if b and len(he["blocks"][i]) == 1 and 1 < len(b.get("en", [])) <= 3:
            nxt = got.get(i + 2, {}).get("en") or [""]
            keep = [s for j, s in enumerate(b["en"]) if j == 0 or s.strip() != nxt[0].strip()]  # repeat of next line
            b["en"] = [" ".join(s.strip() for s in keep)]
            d.setdefault("regrouped", []).append(f"B{i + 1} joined")
    d["blocks"] = [got[x] for x in sorted(got)]
    return d


def check(n, k, d):
    """Problems of one piece's answer: missing blocks, wrong line counts, ⚠ without a note."""
    he, idx = hebrew(n), pieces(n)[k]
    got = {int(b.get("b", 0)): b for b in d.get("blocks", [])}
    bad = []
    for i in idx:
        b = got.get(i + 1)
        if not b:
            bad.append(f"B{i + 1} missing")
        elif len(b.get("en", [])) != len(he["blocks"][i]):
            bad.append(f"B{i + 1}: {len(b.get('en', []))} English lines for {len(he['blocks'][i])} Hebrew")
        elif b.get("kind") not in KINDS:
            bad.append(f"B{i + 1}: kind {b.get('kind')!r}")
    if [int(b.get("b", 0)) for b in d.get("blocks", [])] != [i + 1 for i in idx]:
        bad.append("the block list is not the block list of this piece (a block twice, or a block of another piece)")
    junk = [b.get("b") for b in d.get("blocks", []) for s in b.get("en", [])
            if not isinstance(s, str) or "\n" in s or re.search(r'"(?:b|kind|en)"\s*:|\]\s*\}|^\s*en"\s*:', s)]
    if junk:   # the quote repair swallowed JSON into a string (m13-1, 05-Dec-2026)
        bad.append(f"JSON fragments inside English lines of blocks {junk[:5]}")
    marks = set(re.findall(r"⚠(\d+)", json.dumps([b.get("en") for b in d.get("blocks", [])], ensure_ascii=False)))
    if marks - set(d.get("notes", {})):
        bad.append(f"⚠ without a note: {sorted(marks - set(d.get('notes', {})), key=int)}")
    return bad


def schema(first):
    """Strict JSON schema of an answer (OpenRouter structured output). The first piece also gives the titles."""
    def obj(props):
        return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}
    props = {"blocks": {"type": "array", "items": obj({"b": {"type": "integer"},
                                                         "kind": {"type": "string", "enum": list(KINDS)},
                                                         "en": {"type": "array", "items": {"type": "string"}}})},
             "notes": {"type": "array", "items": obj({"n": {"type": "integer"}, "he": {"type": "string"},
                                                       "note": {"type": "string"}})}}
    if first:
        props = {"title_en": {"type": "string"}, "short_en": {"type": "string"}, **props}
    return obj(props)


def from_ids(n, k, d):
    """An answer with line ids -> (answer in the stored form, problems). The whole ordered list of ids must be the
    list of the input, and every line must have English. The blocks are then rebuilt from the ids, so a wrong
    grouping by the model does no harm, and a line that is left out or given twice is always seen."""
    he, idx = hebrew(n), pieces(n)[k]
    want = [f"{i + 1}.{j + 1}" for i in idx for j in range(len(he["blocks"][i]))]
    got, kind = [], {}
    for b in d.get("blocks", []):
        if not isinstance(b, dict):
            continue
        pairs = [(str(ln.get("id", "")).strip(), ln.get("en")) for ln in b.get("lines") or []]   # pilot form (m21)
        for x in b.get("en") or []:                   # compact form: "12.3 English"; no id -> "" -> rejected
            if isinstance(x, str) and not x.strip():
                continue                              # an empty string between two lines (m26-4): nothing is lost
            m = re.match(r"\s*(\d+\.\d+)[\s|:]*(.*)", x, re.S) if isinstance(x, str) else None
            pairs.append((m.group(1), m.group(2)) if m else ("", x))
        for i, e in pairs:
            got.append((i, e))
            kind.setdefault(i.split(".")[0], b.get("kind"))
    ids, bad = [g[0] for g in got], []
    diff = [x for x in range(len(want))] if len(ids) != len(want) else [x for x in range(len(want)) if ids[x] != want[x]]
    fixed = None
    if len(ids) == len(want) and len(diff) == 1:
        # one id is wrong at its own place and every other id is in its place (m23-1: "2.2" written for "20.2"):
        # a slip in the id, not a lost or doubled line, which would shift the ids that follow
        fixed = f"{ids[diff[0]]} read as {want[diff[0]]}"
        got[diff[0]] = (want[diff[0]], got[diff[0]][1])
        ids = [g[0] for g in got]
    if ids != want:
        seen = set(ids)
        missing = [x for x in want if x not in seen]
        extra = [x for x in ids if x not in set(want)]
        twice = sorted({x for x in ids if ids.count(x) > 1})
        bad.append(f"line ids differ from the input ({len(ids)} for {len(want)}): missing {missing[:5]}, not in the "
                   f"input {extra[:5]}, twice {twice[:5]}" + ("" if missing or extra or twice else "; order differs"))
    blank = [i for i, e in got if not isinstance(e, str) or not e.strip()]
    if blank:
        bad.append(f"no English for {blank[:5]}")
    if bad:
        return None, bad
    en = dict(got)
    blocks = [{"b": i + 1, "kind": kind.get(str(i + 1)),
               "en": [en[f"{i + 1}.{j + 1}"] for j in range(len(he["blocks"][i]))]} for i in idx]
    notes = {str(x.get("n")): {"he": x.get("he", ""), "note": x.get("note", "")} for x in d.get("notes") or []}
    return {**{t: d[t] for t in ("title_en", "short_en") if t in d}, "format": "line ids",
            **({"id_slip": fixed} if fixed else {}),
            "blocks": blocks, "notes": notes}, []


def accept(n, k, raw):
    """A raw answer -> (answer, problems). Answers with line ids (from 06-Dec-2026) and the older answers with
    lists of English lines are both read."""
    d = parse(raw)
    if not d:
        return None, ["no JSON"]
    if isinstance(d.get("notes"), list) or any(isinstance(b, dict) and "lines" in b for b in d["blocks"]):
        ans, bad = from_ids(n, k, d)
        if bad:
            return None, bad
    else:
        ans = regroup(n, k, d)
    bad = check(n, k, ans)
    return (None, bad) if bad else (ans, [])


LOCK, RESERVED = threading.Lock(), [0.0]     # money reserved for the calls that are in flight
STOP = threading.Event()     # set when the key refuses a call (HTTP 401/402/403): no new calls are started


class Tee:
    """Print to the terminal and to a log file (logs/mt_<date>.log), line by line."""
    def __init__(self, path):
        self.out, self.f = sys.stdout, open(path, "a", encoding="utf-8")

    def write(self, s):
        self.out.write(s)
        self.f.write(s)
        self.f.flush()

    def flush(self):
        self.out.flush()


def spent():
    """All money spent on pieces in data/mt: finished, rejected attempts and failed pieces (old-m03 not counted)."""
    total = 0.0
    for p in MT.glob("m*.argon.json"):     # the accepted attempt only: "cost" of a piece also holds its rejected
        d = json.loads(p.read_text(encoding="utf-8"))          # attempts, and those are counted below
        total += 0 if d.get("salvaged_from") else ((d.get("usage") or {}).get("cost") or 0)
    return total + sum(json.loads(p.read_text(encoding="utf-8")).get("cost") or 0
                       for p in MT.glob("m*.rejected-*.json"))


def salvage(n, k):
    """Re-parse saved raw answers of rejected attempts with the current parser; keep the first one that passes."""
    for p in sorted(MT.glob(f"{name(n, k)}.rejected-*.json")):
        r = json.loads(p.read_text(encoding="utf-8"))
        ans, _ = accept(n, k, r.get("raw_answer") or "")
        if ans:
            (MT / f"{name(n, k)}.argon.json").write_text(json.dumps(
                {"model": MODEL, "effort": EFFORT, "cost": 0, "salvaged_from": p.name, "usage": r.get("usage"), **ans},
                ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"{name(n, k)}: salvaged from {p.name}", flush=True)
            return True
    return False


def run_one(n, k, key):
    import requests
    out = MT / f"{name(n, k)}.argon.json"
    if out.exists() or salvage(n, k):
        return
    if STOP.is_set():
        print(f"{name(n, k)}: not started (the key refused a call)", flush=True)
        return
    he = hebrew(n)
    size = sum(letters(x) for i in pieces(n)[k] for x in he["blocks"][i])
    est = 0.02 + 0.06 * size / 1000      # dollars; above the measured $0.030-0.042 per 1,000 letters
    with LOCK:                            # the check and the reservation are one step: workers cannot overrun
        if spent() + RESERVED[0] + est > BUDGET:
            print(f"{name(n, k)}: not started: budget ${BUDGET:.2f}, spent ${spent():.2f}, in flight "
                  f"${RESERVED[0]:.2f}, this piece up to ${est:.2f}", flush=True)
            return
        RESERVED[0] += est
    try:
        call_piece(n, k, key, out)
    finally:
        with LOCK:
            RESERVED[0] -= est


def call_piece(n, k, key, out):
    import requests
    p = prompt(n, k)
    body = {"model": MODEL, "max_tokens": MAX_TOKENS, "messages": [{"role": "user", "content": p}],
            "reasoning": {"effort": EFFORT}, "usage": {"include": True},
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": "piece", "strict": True, "schema": schema(k == 0)}}}
    if not LOOSE:
        body["provider"] = {"require_parameters": True}
    cost, t, err, rejected = 0.0, time.time(), "", 0
    for attempt in range(3):
        if STOP.is_set():
            return
        if rejected >= 2:      # at most one paid retry after an answer that failed the checks
            break
        print(f"{name(n, k)}: calling {MODEL} (attempt {attempt + 1}) ...", flush=True)
        try:
            r = requests.post("https://openrouter.ai/api/v1/chat/completions",
                              headers={"Authorization": "Bearer " + key}, json=body, timeout=1800)
            d = r.json()
        except Exception as e:
            err = repr(e)[:300]
            print(f"{name(n, k)}: error {err}", flush=True)
            time.sleep(20 * (attempt + 1))
            continue
        if not r.ok or "error" in d:
            err = f"HTTP {r.status_code}: {str(d.get('error', d))[:300]}"
            print(f"{name(n, k)}: {err}", flush=True)
            if r.status_code in (401, 402, 403):     # no credit, or the key's limit: more calls will fail too
                STOP.set()
                print(f"NOTICE FOR THE OWNER: OpenRouter refused the call ({r.status_code}). Top up the key or "
                      f"raise its limit, then start the same command again (finished pieces are skipped; a refused "
                      f"call costs nothing). With a low balance use --workers=1.", flush=True)
                return
            time.sleep(20 * (attempt + 1))
            continue
        u = d.get("usage") or {}
        cost += u.get("cost") or 0
        raw = d["choices"][0]["message"]["content"] or ""
        finish = d["choices"][0].get("finish_reason")
        ans, bad = accept(n, k, raw)
        if finish == "length":
            bad = [f"cut off at max_tokens {MAX_TOKENS} (finish_reason length)"] + bad
        if not bad:
            idx = pieces(n)[k]
            out.write_text(json.dumps({"model": MODEL, "effort": EFFORT, "seconds": round(time.time() - t, 1),
                                       "cost": cost, "usage": u, "finish_reason": finish,
                                       "block_range": [idx[0] + 1, idx[-1] + 1], **ans},
                                      ensure_ascii=False, indent=1), encoding="utf-8")
            (MT / f"{name(n, k)}.raw.txt").write_text(raw, encoding="utf-8")     # as sent, for cost analysis
            print(f"{name(n, k)}: ok, {len(ans['blocks'])} blocks, {len(ans.get('notes', {}))} notes, "
                  f"{time.time() - t:.0f} s, ${cost:.3f}", flush=True)
            return
        print(f"{name(n, k)}: answer rejected: {'; '.join(bad[:5])}", flush=True)
        rejected += 1
        j = 1 + max([int(m.group(1)) for q in MT.glob(f"{name(n, k)}.rejected-*.json")
                     if (m := re.search(r"rejected-(\d+)", q.name))] or [0])
        (MT / f"{name(n, k)}.rejected-{j}.json").write_text(
            json.dumps({"cost": u.get("cost"), "finish_reason": finish, "usage": u, "problems": bad,
                        "raw_answer": raw}, ensure_ascii=False, indent=1), encoding="utf-8")
    # a failed piece still cost money: record it so the budget counts it
    (MT / f"{name(n, k)}.failed.json").write_text(json.dumps({"cost": cost, "last_error": err}), encoding="utf-8")
    print(f"{name(n, k)}: FAILED (${cost:.3f}); last error: {err or 'answer rejected'}", flush=True)


def review_refs(n, lines):
    """Apply the decisions of the reference review (data/ref-review.tsv: maḥberet, line, old reference, new reference
    or empty to delete, reason). The line number is that of check_refs.py: the English lines, counted without the
    @kind lines and the empty lines. A row whose old reference is not in its line is reported and not applied."""
    import csv
    p = DATA / "ref-review.tsv"
    if not p.exists():
        return lines
    rows = [r for r in list(csv.reader(open(p, encoding="utf-8-sig"), delimiter="\t"))[1:] if r and int(r[0]) == n]
    at = [i for i, s in enumerate(lines) if s.strip() and not s.startswith("@")]
    for _, ln, old, new, *_ in rows:
        i = at[int(ln) - 1]
        if old not in lines[i]:
            print(f"maḥberet {n} line {ln}: {old} not found; review row not applied")
            continue
        lines[i] = lines[i].replace(old, new) if new else re.sub(r" ?" + re.escape(old), "", lines[i]).strip()
    return lines


def assemble(n):
    he = hebrew(n)
    ps = pieces(n)
    answers = [json.loads((MT / f"{name(n, k)}.argon.json").read_text(encoding="utf-8")) for k in range(len(ps))]
    for k, a in enumerate(answers):     # a saved answer must be the answer for this piece's blocks
        if [int(b["b"]) for b in a["blocks"]] != [i + 1 for i in ps[k]]:
            sys.exit(f"{name(n, k)}: the saved answer has other blocks than the piece (B{ps[k][0] + 1}-"
                     f"B{ps[k][-1] + 1}); not assembled")
    lines, notes, kind, nn = [], {}, None, 0
    blocks = {}
    for a in answers:
        ren = {}
        for old, v in sorted(a.get("notes", {}).items(), key=lambda x: int(x[0])):
            nn += 1
            ren[old] = str(nn)
            notes[str(nn)] = v if isinstance(v, dict) else {"he": "", "note": str(v)}
        for b in a["blocks"]:
            en = [re.sub(r"⚠(\d+)", lambda m: "⚠" + ren.get(m.group(1), m.group(1)), s).strip() for s in b["en"]]
            blocks[int(b["b"])] = (b["kind"], en)
    for i in range(len(he["blocks"])):
        k, en = blocks[i + 1]
        if k != kind:
            if lines:
                lines.append("")
            lines.append(f"@{k}")
            kind = k
        elif lines:
            lines.append("")
        lines += [s if s else "—" for s in en]
    lines = review_refs(n, lines)
    (DATA / f"mahberet-{n:02d}.en.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    (DATA / f"mahberet-{n:02d}.notes.json").write_text(json.dumps(notes, ensure_ascii=False, indent=1),
                                                       encoding="utf-8")
    meta = {"title_en": answers[0].get("title_en", f"The {ORD[n]} Maḥberet"), "short_en": answers[0].get("short_en", "")}
    (MT / f"m{n:02d}.titles.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    cost = sum(a.get("cost") or 0 for a in answers)
    print(f"maḥberet {n}: {len(he['blocks'])} blocks, {sum(len(b) for b in he['blocks'])} lines, {len(notes)} notes, "
          f"${cost:.3f}; {meta}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    nums = [int(a) for a in sys.argv[2:] if a.isdigit()]
    MT.mkdir(parents=True, exist_ok=True)
    if cmd == "partition":
        make_partition(nums)
    elif cmd == "check":      # the saved answers against the present checks (no API call)
        for n in nums:
            for k in range(len(pieces(n))):
                f = MT / f"{name(n, k)}.argon.json"
                bad = check(n, k, json.loads(f.read_text(encoding="utf-8"))) if f.exists() else ["no answer file"]
                print(f"{name(n, k)}: {'ok' if not bad else '; '.join(bad[:4])}")
    elif cmd == "prep":
        for n in nums:
            for k in range(len(pieces(n))):
                p = prompt(n, k)
                (MT / f"{name(n, k)}.prompt.txt").write_text(p, encoding="utf-8")
                print(f"{name(n, k)}: {len(p)} chars, {letters(p)} Hebrew letters")
    elif cmd == "run":
        key = KEY_FILE.read_text(encoding="utf-8").strip()
        (ROOT / "logs").mkdir(exist_ok=True)
        sys.stdout = Tee(ROOT / "logs" / f"mt_{time.strftime('%Y-%m-%d_%H%M')}.log")
        jobs = [(n, k) for n in nums for k in range(len(pieces(n)))]
        print(f"{len(jobs)} pieces; spent so far ${spent():.2f}, budget ${BUDGET:.2f}", flush=True)
        with ThreadPoolExecutor(min(WORKERS, len(jobs))) as ex:
            list(ex.map(lambda j: run_one(j[0], j[1], key), jobs))
        print(f"spent so far ${spent():.2f}")
    elif cmd == "assemble":
        for n in nums:
            assemble(n)
    elif cmd == "cost":
        rej = sum(json.loads(p.read_text(encoding="utf-8")).get("cost") or 0 for p in MT.glob("m*.rejected-*.json"))
        print(f"spent ${spent():.2f} in all: ${spent() - rej:.2f} on accepted answers, ${rej:.2f} on rejected "
              f"attempts. Not in this sum: calls that were stopped before they returned.")
    else:
        sys.exit(__doc__)
