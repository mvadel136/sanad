"""Findings, readings 2 and 3 (27 Nov 2026, owner: "every claim verified twice or three times; only what is 99-100% sure").
Every published finding already had ONE reading of the page images (reading A: Opus 5.5 on Bedrock, or a Claude Code agent). Here two
more INDEPENDENT readers read the same printed pages: reading B = Claude Sonnet 5.5, reading C = Claude Opus 5.5 (a fresh call, other
prompt). They get the page image (two high-resolution halves), the act and article to look at and the first words of the sentence
(digits removed), NEVER the values the finding is about. Code then compares:
  C1 dates          the date each reader copied (parsed to ISO) with the stored date of that edition
  C3 amounts / C4   the numbers each reader copied (digits of each number) with the stored numbers of that sentence, in order
Per edition: AGREE (B and C both match the stored reading), CORRECTED (B and C agree with each other, not with the stored reading),
DISAGREE (B and C differ). Per finding: CONFIRMED_3 when every edition is AGREE; otherwise HELD (kept out of the public list until a
human or a further reading settles it), with the readings kept. Nothing is deleted: results go to findings/recheck-3.jsonl.
Usage: ./sanad-run uv run -q --with boto3 --with pillow --with numpy python recheck_findings.py --stop-usd 2100 [--limit N] [--keys FILE]
"""
import argparse, concurrent.futures as cf, glob, io, json, os, re, sys, threading, time

import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from bench import split_halves
from act_index import parse_date

F = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings")
CORPUS = os.path.expanduser("~/Desktop/aiokay/data")
READERS = {"B": ("eu.anthropic.claude-sonnet-5-5", 2.2, 11.0), "C": ("eu.anthropic.claude-opus-5-5", 4.4, 22.0)}
LOCK = threading.Lock()
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

P_HEAD = {"B": """Image: one page of the Journal officiel of Mauritania ({lang} edition), in two halves (top, then bottom).
Find the heading of {what}. Its number may be printed in several ways ({num}-{year}, {year}-{num}, {num}/{yy}...).
Copy EXACTLY as printed, character by character: the full heading line (type, number, date). Do not correct anything; write [?] for a
character you cannot read. JSON only: {{"found": true/false, "heading_as_printed": "...", "date_as_printed": "...", "legible": "clear|partly|no"}}""",
          "C": """You are a careful proof-reader of the Official Gazette of Mauritania ({lang} edition). The page is given as two images (upper half,
lower half). Locate the act {what} (number possibly printed {num}-{year}, {year}-{num} or {num}/{yy}) and transcribe its heading exactly as
it is printed on the page, including the date in words or digits, without normalising or fixing typos ([?] for unreadable characters).
Reply with JSON only: {{"found": true/false, "heading_as_printed": "...", "date_as_printed": "...", "legible": "clear|partly|no"}}"""}
P_SENT = {"B": """Image: one page of the Journal officiel of Mauritania ({lang} edition), in two halves (top, then bottom).
In {subject}, find the sentence that begins approximately with: «{anchor} …».
Copy that WHOLE sentence EXACTLY as printed, character by character, numbers exactly as printed (keep dots, spaces and every digit; do
not convert words to digits or digits to words; write [?] for any character you cannot read). JSON only:
{{"found": true/false, "sentence_as_printed": "...", "legible": "clear|partly|no"}}""",
          "C": """You are a careful proof-reader of the Official Gazette of Mauritania ({lang} edition). The page is given as two images (upper half,
lower half). The text concerned is {subject}. Locate the sentence starting roughly «{anchor} …» and transcribe the complete sentence
exactly as printed: every digit, dot and space in the numbers, every number written in words, no corrections ([?] for unreadable
characters). Reply with JSON only: {{"found": true/false, "sentence_as_printed": "...", "legible": "clear|partly|no"}}"""}
LANGN = {"fr": "French", "ar": "Arabic"}


ARTLAB = re.compile(r"^\s*(?:art(?:icle)?\.?\s*\d+\s*(?:er)?\s*[:.\-–]?|المادة\s*\d+\s*[:.\-–]?)", re.I)


def nums(s):
    """The numbers of a text, in order, as digit strings ("250.000" and "250 000" -> "250000"; "5000.000" -> "5000000"). A leading
    article label ("Article 2 :", "المادة 2:") is not part of the sentence's values (pilot 27 Nov: one reader copied it, one did not)."""
    s = ARTLAB.sub("", (s or "").translate(DIGT))
    return [re.sub(r"\D", "", m) for m in re.findall(r"\d(?:[\d.,]|\s(?=\d{3}(?!\d)))*", s)]


def _lev1(a, b):
    """True when a and b differ by at most one edit (a printed or copied misspelling of a month: أغشطس / أغسطس)."""
    if abs(len(a) - len(b)) > 1:
        return False
    if len(a) == len(b):
        return sum(x != y for x, y in zip(a, b)) <= 1
    if len(a) > len(b):
        a, b = b, a
    return any(a == b[:i] + b[i + 1:] for i in range(len(b)))


def _fix_months(t):
    from act_index import AR_MONTHS, FR_MONTHS
    names = list(AR_MONTHS) + list(FR_MONTHS)
    out = []
    for w in t.split():
        lw = w.lower()
        if len(lw) >= 4 and lw not in names and not re.search(r"\d", lw):
            m = next((n for n in names if len(n) >= 4 and _lev1(lw, n)), None)
            w = m or w
        out.append(w)
    return " ".join(out)


def iso(printed, lang):
    """ISO date of a printed date, searched from each number in the string ("صادر بتاريخ 07 يناير 2021" -> 2021-01-07). Arabic print
    details normalised first (27 Nov): tatweel (مـايو), digits glued to the month (16يناير), a month misspelt by one letter (أغشطس)."""
    t = (printed or "").translate(DIGT).replace("ـ", "")
    t = re.sub(r"(\d)([^\d\s./\-])", r"\1 \2", t); t = re.sub(r"([^\d\s./\-])(\d)", r"\1 \2", t)
    t = _fix_months(t)
    for m in re.finditer(r"\d{1,2}", t):
        d = parse_date(t[m.start():], lang)
        if d:
            return d
    return None


def key_nums(mine, theirs):
    """The figures a finding is about: those this edition prints and the other does not (3+ digits first); else all 3+ digit figures."""
    from collections import Counter
    m, o = Counter(mine), Counter(theirs)
    diff = [n for n in (m - o).elements() if len(n) >= 3] or [n for n in (m - o).elements() if len(n) >= 2]
    return diff or [n for n in mine if len(n) >= 3] or mine


def contains(reader, key):
    from collections import Counter
    return reader is not None and not (Counter(key) - Counter(reader))


def words_phrase(finding):
    m = re.search(r"words\s+(.+?)\s*(?:\(|/\s*digits)", finding or "")
    return m.group(1) if m else None


def fold(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or ""); s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ـ", "").lower()
    s = re.sub(r"[إأآا]", "ا", s).replace("ى", "ي").replace("ة", "ه")
    return re.sub(r"[^\w]+", "", s)


def anchor(text):
    w = re.sub(r"[\d٠-٩]+[\d٠-٩.,\s]*", " ", text or "").split()
    return " ".join(w[:7])


def partial_in(phrase, sent):
    """Share of the (folded) phrase found in the (folded) sentence, in order (1.0 = copied identically)."""
    import difflib
    a, b = fold(phrase), fold(sent)
    if not a:
        return 0.0
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return sum(m.size for m in sm.get_matching_blocks()) / len(a)


def verdict_for(f, ed, rec, readings):
    """Compare readings B and C of one edition with the stored reading. Returns (verdict, stored, got_B, got_C)."""
    if f["check"] in ("C1_fr_ar_date", "C7_issue_date"):
        stored = rec.get("date_iso")
        got = {rd: ((iso(r.get("date_as_printed"), ed) or iso(r.get("heading_as_printed"), ed)) if r.get("found") else None) for rd, r in readings.items()}
        if got["B"] and got["B"] == got["C"] == stored:
            return "AGREE", stored, got["B"], got["C"]
        return ("CORRECTED" if got["B"] and got["B"] == got["C"] else "DISAGREE"), stored, got["B"], got["C"]
    other = f.get("ar" if ed == "fr" else "fr") if f["check"] == "C3_fr_ar_amount" else None
    key = key_nums(nums(rec.get("text_as_printed")), nums((other or {}).get("text_as_printed")) if other else [])
    got = {rd: (nums(r.get("sentence_as_printed")) if r.get("found") else None) for rd, r in readings.items()}
    ok = all(contains(got[rd], key) for rd in ("B", "C"))
    if ok and f["check"] == "C4_words_digits":
        ph = words_phrase(f.get("finding"))
        if ph:
            ok = all(partial_in(ph, readings[rd].get("sentence_as_printed") or "") >= 0.85 for rd in ("B", "C"))
    if ok:
        return "AGREE", key, got["B"], got["C"]
    both = got["B"] is not None and got["C"] is not None and sorted(got["B"]) == sorted(got["C"]) and got["B"]
    return ("CORRECTED" if both else "DISAGREE"), key, got["B"], got["C"]


def rescore():
    """Recompute every verdict from the readings already stored (no model call)."""
    import shutil
    fs = {json.loads(l)["key"]: json.loads(l) for l in open(os.path.join(F, "verified.jsonl")) if l.strip()}
    p = os.path.join(F, "recheck-3.jsonl"); shutil.copy(p, p + ".before-rescore")
    rows = [json.loads(l) for l in open(p) if l.strip()]
    from collections import Counter
    c = Counter()
    for r in rows:
        f = fs.get(r["key"])
        recs = dict(records(f)) if f else {}
        for ed, e in r["editions"].items():
            if "readings" in e and ed in recs:
                e["verdict"], e["stored"], e["B"], e["C"] = verdict_for(f, ed, recs[ed], e["readings"])
        r["verdict"] = "CONFIRMED_3" if (r["editions"] and all(e["verdict"] == "AGREE" for e in r["editions"].values())) or r.get("resolved_by") else "HELD"
        c[r["verdict"]] += 1
    with open(p, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("rescored", dict(c))


def pdf_rel(fn):
    hits = glob.glob(os.path.join(CORPUS, "**", fn), recursive=True)
    return os.path.relpath(hits[0], CORPUS) if hits else None


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def records(f):
    """(edition, stored record) pairs of one finding that carry printed evidence."""
    out = []
    for ed in ("fr", "ar"):
        if isinstance(f.get(ed), dict) and f[ed].get("file"):
            out.append((ed, f[ed]))
    if isinstance(f.get("page"), dict) and f["page"].get("file"):
        out.append(("ar" if f["page"]["file"].endswith("-ar.pdf") else "fr", f["page"]))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--keys", default=None); ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--out", default="recheck-3.jsonl"); ap.add_argument("--table", action="store_true"); a = ap.parse_args()
    if a.table:
        for rd in P_SENT:
            P_SENT[rd] = P_SENT[rd].replace("JSON only:", "If the amount is given in a table or list right after the sentence, add the row(s) that give it to the copy. JSON only:").replace(
                "Reply with JSON only:", "If the amount is given in a table or list right after the sentence, add the row(s) that give it. Reply with JSON only:")
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(read_timeout=300, retries={"max_attempts": 3}))
    fs = [json.loads(l) for l in open(os.path.join(F, "verified.jsonl")) if l.strip()]
    fs = [f for f in fs if f.get("status") == "CONFIRMED"]
    if a.keys:
        want = {l.strip() for l in open(a.keys) if l.strip()}; fs = [f for f in fs if f["key"] in want]
    out_p = os.path.join(F, a.out)
    done = {json.loads(l)["key"] for l in open(out_p)} if os.path.exists(out_p) else set()
    fs = [f for f in fs if f["key"] not in done and records(f)]
    if a.limit:
        fs = fs[:a.limit]
    print(f"{len(fs)} findings to re-read (2 readers each edition)", flush=True)
    base = ledger_total(); spent = [0.0]

    def ask(reader, imgs, prompt):
        model, pin, pout = READERS[reader]
        content = [{"image": {"format": "png", "source": {"bytes": b}}} for b in imgs] + [{"text": prompt}]
        for attempt in range(6):
            try:
                r = cl.converse(modelId=model, messages=[{"role": "user", "content": content}], inferenceConfig={"maxTokens": 6000}); break
            except Exception as e:
                print("retry", reader, type(e).__name__, str(e)[:80], flush=True); time.sleep(20 * (attempt + 1))
        else:
            return {"found": False, "error": "no answer"}
        u = r["usage"]; cost = (u["inputTokens"] * pin + u["outputTokens"] * pout) / 1e6
        raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        i = raw.find("{")
        try:
            js, _ = json.JSONDecoder().raw_decode(raw[i:])
        except Exception:
            js = {"found": False, "parse_error": raw[:200]}
        with LOCK:
            spent[0] += cost
            with open(os.path.join(HERE, "ledger.jsonl"), "a") as fh:
                fh.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": f"recheck-findings-{reader}",
                                     "model": model.split(".")[-1], "page": prompt[:40], "in": u["inputTokens"], "out": u["outputTokens"],
                                     "cost_usd": round(cost, 6), "latency_s": 0, "stop": r.get("stopReason")}) + "\n")
        return js

    def one(f):
        if base + spent[0] > a.stop_usd - 1:
            return None
        res = {"key": f["key"], "check": f["check"], "kind": f.get("kind"), "editions": {}, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        for ed, rec in records(f):
            rel = pdf_rel(rec["file"])
            pg = rec.get("page") or (1 if f["check"] == "C7_issue_date" else None)
            if not rel or not pg:
                res["editions"][ed] = {"verdict": "DISAGREE", "why": "PDF or page not found"}; continue
            try:
                imgs = split_halves({"path": rel, "page": pg, "key": f"recheck-{rec['file']}-{pg}"}, 200)
            except Exception as e:
                res["editions"][ed] = {"verdict": "DISAGREE", "why": f"render failed: {type(e).__name__}"}; continue
            readings = {}
            if f["check"] == "C7_issue_date":
                what = "the masthead of this issue of the Journal officiel (its issue number and its date)"
                for rd in ("B", "C"):
                    readings[rd] = ask(rd, imgs, P_HEAD[rd].format(lang=LANGN[ed], what=what, num="", year="", yy="").replace(
                        " Its number may be printed in several ways (-, --, /...).", "").replace(" (number possibly printed -,  or /)", ""))
                stored = rec.get("date_iso")
                got = {rd: (iso(r.get("date_as_printed"), ed) or iso(r.get("heading_as_printed"), ed) if r.get("found") else None) for rd, r in readings.items()}
                v = "AGREE" if got["B"] and got["B"] == got["C"] == stored else ("CORRECTED" if got["B"] and got["B"] == got["C"] else "DISAGREE")
                res["editions"][ed] = {"verdict": v, "stored": stored, "B": got["B"], "C": got["C"], "readings": readings}
            elif f["check"] == "C1_fr_ar_date":
                typ, num, yr = (f["key"].split(":", 1)[1].split()[0], *re.findall(r"(\d+)-(\d{4})", f["key"])[0])
                what = f"{typ} n° {num} of {yr}" if ed == "fr" else f"{typ} (in Arabic: {'مرسوم' if typ == 'décret' else 'مقرر' if typ == 'arrêté' else 'قانون' if typ == 'loi' else 'أمر قانوني' if typ == 'ordonnance' else 'قرار'}) number {num} of {yr}"
                for rd in ("B", "C"):
                    readings[rd] = ask(rd, imgs, P_HEAD[rd].format(lang=LANGN[ed], what=what, num=num, year=yr, yy=yr[2:]))
                stored = rec.get("date_iso")
                got = {rd: (iso(r.get("date_as_printed"), ed) or iso(r.get("heading_as_printed"), ed) if r.get("found") else None) for rd, r in readings.items()}
                if got["B"] and got["B"] == got["C"] == stored:
                    v = "AGREE"
                elif got["B"] and got["B"] == got["C"]:
                    v = "CORRECTED"
                else:
                    v = "DISAGREE"
                res["editions"][ed] = {"verdict": v, "stored": stored, "B": got["B"], "C": got["C"], "readings": readings}
            else:
                text = rec.get("text_as_printed") or ""
                subj = f["subject"]
                for rd in ("B", "C"):
                    readings[rd] = ask(rd, imgs, P_SENT[rd].format(lang=LANGN[ed], subject=subj, anchor=anchor(text)))
                stored = nums(text)
                got = {rd: (nums(r.get("sentence_as_printed")) if r.get("found") else None) for rd, r in readings.items()}
                if got["B"] is not None and got["B"] == got["C"] == stored:
                    v = "AGREE"
                elif got["B"] is not None and got["B"] == got["C"]:
                    v = "CORRECTED"
                else:
                    v = "DISAGREE"
                res["editions"][ed] = {"verdict": v, "stored": stored, "B": got["B"], "C": got["C"], "readings": readings}
        res["verdict"] = "CONFIRMED_3" if res["editions"] and all(e["verdict"] == "AGREE" for e in res["editions"].values()) else "HELD"
        with LOCK:
            with open(out_p, "a") as fh:
                fh.write(json.dumps(res, ensure_ascii=False) + "\n")
        return res["verdict"]

    from collections import Counter
    c = Counter()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for k, v in enumerate(ex.map(one, fs), 1):
            c[v] += 1
            if k % 20 == 0:
                print(f"{k}/{len(fs)} {dict(c)} ${spent[0]:.2f}", flush=True)
    print(f"done {dict(c)} ${spent[0]:.2f} -> {out_p}", flush=True)
    if a.out == "recheck-3.jsonl":
        rescore()


if __name__ == "__main__":
    rescore() if "--rescore" in sys.argv else main()
