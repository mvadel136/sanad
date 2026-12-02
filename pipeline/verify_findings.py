"""Independent verification of law-audit findings ON THE PAGE IMAGES (owner's request, 23 Nov 2026).
The verifier (Claude Opus 5.5, Bedrock EU) never sees our OCR text: it gets the scanned page(s) and is asked to copy the act's
heading exactly as printed. Code then compares its reading with the finding. Statuses:
  CONFIRMED     the images show what the finding says (e.g., the two editions print different dates)
  REJECTED      the images contradict the finding (then the error was in OUR text: useful to correct the OCR)
  UNCLEAR       heading not found or not legible on an image
Evidence kept for every candidate: the page images (PNG) + the verifier's verbatim readings + model + time.
Output: projet-E-agent-juridique/04-analyse/findings/{verified.jsonl, FINDINGS.md, evidence/<id>/*.png}
Usage: ./sanad-run uv run -q --with boto3 --with pillow python verify_findings.py --check C1_fr_ar_date --stop-usd 1000 [--limit N]
"""
import argparse, glob, json, os, re, shutil, sqlite3, sys, time
import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from bench import render, split_halves
from act_index import parse_date

D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
F = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings")
CORPUS = os.path.expanduser("~/Desktop/aiokay/data")
MODEL, PIN, POUT = "eu.anthropic.claude-opus-5-5", 4.4, 22.0
PROMPT = """Image: one page of the Journal officiel of Mauritania ({lang} edition).
Find on this page the heading of {what} number {num} of {year} (the number may be printed as {num}-{year}, {year}-{num}, {num}-{yy} or {num}/{yy}).
Copy that heading EXACTLY as printed: the act type, the number and the date, character by character, in the page's language.
Also copy the first 15 words of the act's title or subject, as printed, right after the date.
Answer with JSON only: {{"found": true/false, "heading_as_printed": "...", "date_as_printed": "...", "title_as_printed": "...", "legible": "clear|partly|no"}}
If the act is not on this page, found=false. Do not guess any character you cannot read; write [?] instead."""
LIST_PROMPT = """Image: one page of the Journal officiel of Mauritania ({lang} edition).
List EVERY act heading printed on this page (lois, ordonnances, décrets, arrêtés, décisions / قانون، أمر قانوني، مرسوم، مقرر، قرار),
including headings in a table of contents. For each, copy exactly as printed: the type, the number, the date, and the first 12 words of the title.
Answer with JSON only: {{"headings": [{{"type": "...", "number_as_printed": "...", "date_as_printed": "...", "title_as_printed": "...", "legible": "clear|partly|no"}}]}}
Do not guess characters you cannot read; write [?] instead."""
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


DATE_RX = re.compile(r"\d{1,2}\s*(?:er)?\s+[^\d\s/.\-]{3,}\.?\s+\d{4}|\d{1,2}\s*[/.\-]\s*\d{1,2}\s*[/.\-]\s*\d{2,4}")


def iso_of(printed, lang):
    """Date of a printed heading, wherever it sits in the string ("du 10 Mars 2005", "صادر بتاريخ 10 مايو 2005")."""
    t = str(printed or "").translate(DIGITS)
    m = DATE_RX.search(t)
    return parse_date(m.group(0), lang) or parse_date(m.group(0), "ar" if lang == "fr" else "fr") if m else None


def status_of(fr, ar):
    ok = all(x.get("found") and x.get("legible", "clear") in ("clear", "partly") and x.get("date_iso") for x in (fr, ar))
    return "UNCLEAR" if not ok else ("CONFIRMED" if fr["date_iso"] != ar["date_iso"] else "REJECTED")


def rescore():
    p = os.path.join(F, "verified.jsonl"); V = [json.loads(l) for l in open(p)]
    for v in V:
        for k, lang in (("fr", "fr"), ("ar", "ar")):
            v[k]["date_iso"] = iso_of(v[k].get("date_as_printed"), lang)
        v["status"] = status_of(v["fr"], v["ar"])
    with open(p, "w") as f:
        for v in V:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    import collections; print(collections.Counter(v["status"] for v in V)); write_md()


def match_heading(hs, num, yr):
    """The listed heading whose printed number is this act's number (any order, zero padding, Arabic digits, 2-digit year)."""
    for h in hs or []:
        g = [x.lstrip("0") or "0" for x in re.findall(r"\d+", str(h.get("number_as_printed", "")).translate(DIGITS))]
        if not g:
            continue
        rest = [x for x in g if x not in (yr, yr[2:])]
        if (rest and rest[0] == num.lstrip("0")) or (len(g) == 1 and g[0] == num.lstrip("0")):
            d = str(h.get("date_as_printed", "")).translate(DIGITS)
            if yr in d or yr in str(h.get("number_as_printed", "")).translate(DIGITS) or yr[2:] in g:
                return h
    return None


TYPE_NAMES = {"décret": ("décret", "مرسوم"), "arrêté": ("arrêté", "مقرر"), "loi": ("loi", "قانون"), "ordonnance": ("ordonnance", "أمر قانوني"),
              "décision": ("décision", "قرار")}


def pdf_path(fn):
    hits = glob.glob(os.path.join(CORPUS, "**", fn), recursive=True)
    return os.path.relpath(hits[0], CORPUS) if hits else None


def ask(cl, img, prompt):
    imgs = img if isinstance(img, list) else [img]
    content = [{"image": {"format": "png", "source": {"bytes": b}}} for b in imgs] + [{"text": prompt + (" The page is given in two halves (top, then bottom)." if len(imgs) > 1 else "")}]
    for attempt in range(8):
        try:
            r = cl.converse(modelId=MODEL, messages=[{"role": "user", "content": content}],
                            inferenceConfig={"maxTokens": 3000}); break
        except Exception as e:
            print("retry", type(e).__name__, str(e)[:100], flush=True); time.sleep(20)
    else:
        return None, 0.0
    u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
    raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
    i = raw.find("{")
    try:
        js, _ = json.JSONDecoder().raw_decode(raw[i:])
    except Exception:
        js = {"found": False, "parse_error": raw[:200]}
    with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "verify-findings", "model": "opus-5.5",
                            "page": prompt[:40], "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0,
                            "stop": r.get("stopReason")}) + "\n")
    return js, cost


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--check", default="C1_fr_ar_date"); ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--recheck-unclear", action="store_true")
    ap.add_argument("--classify", action="store_true"); ap.add_argument("--rescore", action="store_true"); a = ap.parse_args(); assert os.environ.get("SANAD_AWS") == "1"
    if a.classify:
        return classify()
    if a.rescore:
        return rescore()
    os.makedirs(os.path.join(F, "evidence"), exist_ok=True)
    out_p = os.path.join(F, "verified.jsonl")
    prev = [json.loads(l) for l in open(out_p)] if os.path.exists(out_p) else []
    done = {v["key"] for v in prev if not (a.recheck_unclear and v["status"] == "UNCLEAR")}
    if a.recheck_unclear:
        with open(out_p, "w") as f:
            for v in prev:
                if v["status"] != "UNCLEAR":
                    f.write(json.dumps(v, ensure_ascii=False) + "\n")
    C = sqlite3.connect(f"file:{os.path.join(D, 'audit.sqlite')}?mode=ro", uri=True)
    global AX
    AX = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    rows = C.execute("select rowid, check_id, subject, detail, where1, where2 from candidate where check_id=?", (a.check,)).fetchall()
    rows = [r for r in rows if f"{r[1]}:{r[2]}" not in done][: a.limit or None]
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=180))
    print(len(rows), "candidates to verify", flush=True)
    for rid, chk, subj, det, w1, w2 in rows:
        if sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl"))) > a.stop_usd - 1:
            sys.exit("stop-usd")
        tc, nm = subj.split(" "); num, yr = nm.split("-")
        m = re.match(r"FR (\S+) / AR (\S+)", det); dfr, dar = m.group(1), m.group(2)
        key = f"{chk}:{subj}"; ev_dir = os.path.join(F, "evidence", re.sub(r"[^\w-]", "_", key)); os.makedirs(ev_dir, exist_ok=True)
        reads, cost = {}, 0.0
        for lang, w in (("fr", w1), ("ar", w2)):
            fn, p0 = w.rsplit(" p.", 1); p0 = int(p0); rel = pdf_path(fn)
            if not rel:
                reads[lang] = {"found": False, "error": "pdf not found"}; continue
            occ = [r[0] for r in AX.execute("select distinct page from occurrence where file=? and type_class=? and number=? and number_year=? order by in_contents, page",
                                            (fn, tc, num, yr))]
            tries = list(dict.fromkeys([p0] + occ + [p0 + 1]))[:4]
            what = TYPE_NAMES.get(tc, (tc, tc))[0 if lang == "fr" else 1]
            js = {"found": False}; tried = []
            for pg in tries:
                pdict = {"key": f"verify-{fn[:-4]}-p{pg}", "path": rel, "page": pg}
                try:
                    img, wd, ht, sha = render(pdict, 200, 2000)
                except Exception:
                    continue
                if a.recheck_unclear:
                    img = split_halves(pdict, 300)
                if a.recheck_unclear:
                    lj, c = ask(cl, img, LIST_PROMPT.format(lang="French" if lang == "fr" else "Arabic"))
                    h = match_heading((lj or {}).get("headings"), num, yr)
                    r_ = {"found": bool(h), "heading_as_printed": f"{h.get('type', '')} {h.get('number_as_printed', '')} {h.get('date_as_printed', '')}" if h else None,
                          "date_as_printed": h.get("date_as_printed") if h else None, "title_as_printed": h.get("title_as_printed") if h else None,
                          "legible": h.get("legible") if h else None, "headings_on_page": len((lj or {}).get("headings") or [])}
                else:
                    r_, c = ask(cl, img, PROMPT.format(lang="French" if lang == "fr" else "Arabic", what=what, num=num, year=yr, yy=yr[2:]))
                cost += c; r_ = r_ or {"found": False}; tried.append(pg)
                if r_.get("found"):
                    js = r_; js["page"] = pg; js["image_sha256"] = sha
                    open(os.path.join(ev_dir, f"{lang}-{fn[:-4]}-p{pg}.png"), "wb").write(render(pdict, 200, 2000)[0])
                    break
            js["date_iso"] = iso_of(js.get("date_as_printed"), lang)
            js.setdefault("page", p0); js.update(file=fn, pages_tried=tried); reads[lang] = js
        fr, ar = reads.get("fr", {}), reads.get("ar", {})
        status = status_of(fr, ar)
        rec = {"key": key, "check": chk, "subject": subj, "finding": det, "status": status, "fr": fr, "ar": ar,
               "our_text": {"fr_date": dfr, "ar_date": dar}, "verifier": MODEL, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "evidence_dir": os.path.relpath(ev_dir, F), "cost_usd": round(cost, 4), "resolution": "halves-300dpi, list-all-headings" if a.recheck_unclear else "page-2000px"}
        with open(out_p, "a") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        print(status, subj, fr.get("date_as_printed"), "|", ar.get("date_as_printed"), f"${cost:.3f}", flush=True)
    write_md()


def classify():
    """For CONFIRMED records: do the two printed titles describe the same act? (Sonnet, text only, cheap). Adds 'kind'."""
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=120))
    p = os.path.join(F, "verified.jsonl"); V = [json.loads(l) for l in open(p)]
    for v in V:
        if v["status"] != "CONFIRMED" or v.get("kind") or not (v.get("fr") and v.get("ar")):
            continue
        q = (f"French title: {v['fr'].get('title_as_printed')}\nArabic title: {v['ar'].get('title_as_printed')}\n"
             "These are the titles of the act with the same number in the French and Arabic editions of the same issue. Do they describe the same "
             "subject (one is a translation of the other, even if shortened)? Answer SAME if the subject matches; DIFFERENT only if the subjects "
             "clearly differ (e.g. an appointment vs a loan ratification); UNSURE only if a title is unreadable. One word.")
        r = cl.converse(modelId="eu.anthropic.claude-sonnet-5-5", messages=[{"role": "user", "content": [{"text": q}]}], inferenceConfig={"maxTokens": 10})
        u = r["usage"]; cost = (u["inputTokens"] * 2.2 + u["outputTokens"] * 11.0) / 1e6
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "verify-findings", "model": "sonnet-5.5", "page": v["key"],
                                "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0, "stop": r.get("stopReason")}) + "\n")
        ans = "".join(b.get("text", "") for b in r["output"]["message"]["content"]).strip().upper()
        v["kind"] = "same_act_different_date" if ans.startswith("SAME") else "same_number_different_acts" if ans.startswith("DIFF") else "unsure"
    with open(p, "w") as f:
        for v in V:
            f.write(json.dumps(v, ensure_ascii=False) + "\n")
    write_md()


def write_md():
    V = [json.loads(l) for l in open(os.path.join(F, "verified.jsonl"))]
    VA = V; V = [v for v in VA if v.get("check", "C1_fr_ar_date") == "C1_fr_ar_date"]
    import collections
    cnt = collections.Counter(v["status"] for v in V)
    with open(os.path.join(F, "FINDINGS.md"), "w") as f:
        f.write("# Verified findings in the Journal officiel of Mauritania\n\n"
                "Each finding below was found automatically, then checked by an independent AI reader (Claude Opus 5.5) **on the scanned page images**, "
                "without our text. Only CONFIRMED findings are listed as facts; the page images are in `evidence/`. "
                "These are differences in the official publication itself; which version prevails is a legal question (see RESEARCH-LEGAL-RAG).\n\n"
                f"Checked so far: {len(V)} — confirmed {cnt['CONFIRMED']}, rejected (our text was wrong) {cnt['REJECTED']}, unclear {cnt['UNCLEAR']}.\n\n"
                "## French and Arabic editions of the same issue print different dates for the same act\n\n"
                "| act | French edition (as printed) | Arabic edition (as printed) | subject (FR / AR, as printed) | pages | evidence |\n|---|---|---|---|---|---|\n")
        for v in sorted((v for v in V if v["status"] == "CONFIRMED" and v.get("kind", "same_act_different_date") == "same_act_different_date"), key=lambda v: v["subject"]):
            f.write(f"| {v['subject']} | {v['fr'].get('heading_as_printed', '')[:90]} | {v['ar'].get('heading_as_printed', '')[:90]} | "
                    f"{(v['fr'].get('title_as_printed') or '')[:70]} / {(v['ar'].get('title_as_printed') or '')[:70]} | "
                    f"{v['fr'].get('file', '?')} p.{v['fr'].get('page', '?')} / {v['ar'].get('file', '?')} p.{v['ar'].get('page', '?')} | `{v.get('evidence_dir', '')}` |\n")
        V = VA
        for kind, head in (("same_number_different_acts", "The same act number is printed for two DIFFERENT acts in the French and Arabic editions of the same issue"),
                           ("unsure", "Confirmed different dates, but whether it is the same act is unsure (titles to read by a human)")):
            L = [v for v in V if v["status"] == "CONFIRMED" and v.get("kind") == kind]
            if L:
                f.write(f"\n## {head} ({len(L)})\n\n| act number | French (as printed) | Arabic (as printed) | pages | evidence |\n|---|---|---|---|---|\n")
                for v in sorted(L, key=lambda v: v["subject"]):
                    f.write(f"| {v['subject']} | {v['fr'].get('heading_as_printed', '')[:60]} — {(v['fr'].get('title_as_printed') or '')[:60]} | "
                            f"{v['ar'].get('heading_as_printed', '')[:60]} — {(v['ar'].get('title_as_printed') or '')[:60]} | "
                            f"{v['fr'].get('file', '?')} p.{v['fr'].get('page', '?')} / {v['ar'].get('file', '?')} p.{v['ar'].get('page', '?')} | `{v.get('evidence_dir', '')}` |\n")
        H = [v for v in V if v.get("check") == "C6_hierarchy"]
        if H:
            f.write("\n## A lower-ranking text modifies a higher one (hierarchy of norms) — wording confirmed on the images; legality is a question for a jurist\n\n"
                    "Constitution art. 59: a decree may change provisions of a law only after the Conseil constitutionnel declares them regulatory; "
                    "a text may also act under a delegation written in the higher text. These cases are listed for that check, not as proven defects.\n\n")
            for v in H:
                r = v.get("reading") or {}
                f.write(f"- **{v['status']}** — {v['subject']}: « {r.get('heading_as_printed', '')} » — « {(r.get('sentence_as_printed') or '')[:220]} » "
                        f"({v['file']} p.{r.get('page', '?')}; `{v['evidence_dir']}`)\n")
        R = [v for v in V if v["status"] == "REJECTED" and v.get("check", "C1_fr_ar_date") == "C1_fr_ar_date"]
        if R:
            f.write(f"\n## Our OCR text was wrong, the images show the same date ({len(R)}) — to correct in the text\n\n")
            for v in R:
                f.write(f"- {v['subject']}: images FR « {v['fr'].get('date_as_printed')} » / AR « {v['ar'].get('date_as_printed')} »; our text said {v['finding']}\n")


if __name__ == "__main__":
    main()
