"""V1 adoption (27 Nov 2026): apply the change-event corrections on which TWO readers agree (Haiku pass + Sonnet re-check), on a COPY.
Inputs: v1-verify-r2-haiku.jsonl and v1-verify-r2-sonnet.jsonl: the acts flagged by the first Haiku pass (v1-verify-full-haiku.jsonl)
re-read by BOTH models with the corrected kind definitions (27 Nov 18:30). A third check (a blind agent on a sample of the agreed
corrections) comes before adoption.
A correction is applied only when, for the same event (rowid), both readers give the same non-CORRECT verdict, the proof sentence was found
in the act's own text (proof_found), and for WRONG_KIND the same right_kind.
  WRONG_KIND    -> event.kind := right_kind (repeals / repeals_contrary / amends / completes)
  NOT_A_CHANGE  -> event.kind := kind + "_unverified" (the status engine stops stating it; the row and its reason are kept)
  WRONG_TARGET  -> event.kind := kind + "_unverified" (the sentence names another act than the one Sanad applies it to)
  WRONG_ARTICLE -> noted only (method), no change
Every change appends " | V1 <verdict> (haiku+sonnet): <proof>" to event.method, and is listed in v1-applied.jsonl (old and new values).
Nothing is deleted. Refuses to run on the live folder unless --live (adopt only after status_check / citizen_check on the copy).
Usage: SANAD_DATA=<copy dir> python3 -I apply_v1.py [--dry]
"""
import json, os, re, sqlite3, sys

PART = re.compile(r"\barticles?\b|\bart\.|al[iî]n[ée]a|paragraphe|dispositions? transitoires|\bpoint\s+\d|المادة|المواد|الفقرة|البند|أحكام\s+المادة", re.I)
FULL = re.compile(r"\b(?:est|sont)\s+(?:express[ée]ment\s+)?abrog[ée]e?s?\b|abroge\s+et\s+remplace|abrogeant\s+et\s+rempla[cç]ant|\bsont\s+abrog[ée]s\b|يلغى|تلغى|يلغي\s+ويحل|يلغي\s+و\s*يحل", re.I)
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
NOTAMMENT = re.compile(r"notamment|en particulier|وخاصة|و\s*خاصة|وخصوصا|و\s*خصوصا|خصوصا|لا\s*سيما|ولا\s*سيما", re.I)

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
D = os.environ.get("SANAD_DATA") or LIVE
KINDS = ("repeals", "repeals_contrary", "amends", "completes")


def load(p):
    out = {}
    for line in open(os.path.join(HERE, p)):
        for e in json.loads(line)["events"]:
            out[e["rowid"]] = e
    return out


def main():
    if os.path.realpath(D) == os.path.realpath(LIVE) and "--live" not in sys.argv:
        sys.exit("refusing to change the live folder: set SANAD_DATA to a copy (or pass --live after measuring)")
    H, S = load("v1-verify-r2-haiku.jsonl"), load("v1-verify-r2-sonnet.jsonl")
    third = {}
    import glob as _g
    for fp in _g.glob(os.path.expanduser("~/Desktop/ai4good-uae-hackathon/validation/v1-final-check-part*-2026-11-27.jsonl")):
        for line in open(fp):
            if line.strip():
                x = json.loads(line); third[int(x["rowid"])] = x.get("verdict")
    c = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
    applied, counts = [], {}
    for rid, h in H.items():
        s = S.get(rid)
        if not s or h["verdict"] in ("CORRECT", "UNSURE") or s["verdict"] != h["verdict"] or not (h["proof_found"] and s["proof_found"]):
            continue
        v = h["verdict"]
        row = c.execute("select kind, method from event where rowid=?", (rid,)).fetchone()
        if not row or row[0] not in KINDS:
            continue
        e2 = c.execute("select act_id, target_class, target_number, target_year from event where rowid=?", (rid,)).fetchone()
        w = c.execute("select type_class, number, number_year, title from work where act_id=?", (e2[0],)).fetchone()
        if "acting act uncertain" in (row[1] or "") or (w and (w[0], str(w[1]).lstrip("0"), str(w[2])) == (e2[1], str(e2[2]).lstrip("0"), str(e2[3]))):
            counts[("held: acting act uncertain or act targets itself", row[0], "-")] = counts.get(("held: acting act uncertain or act targets itself", row[0], "-"), 0) + 1
            continue
        title = (w[3] if w else "") or ""
        new = row[0]
        if v == "WRONG_KIND":
            if h.get("right_kind") != s.get("right_kind") or s.get("right_kind") not in KINDS or s["right_kind"] == row[0]:
                continue
            own = (c.execute("select source from event where rowid=?", (rid,)).fetchone() or [""])[0] or ""
            if NOTAMMENT.search(" ".join(str(x.get("proof") or "") for x in (h, s)) + " " + own) and {row[0], s["right_kind"]} & {"repeals", "repeals_contrary"}:
                counts[("held: 'notamment' = open legal question", row[0], s["right_kind"])] = counts.get(("held: 'notamment' = open legal question", row[0], s["right_kind"]), 0) + 1
                continue
            new = s["right_kind"]
            if row[0] in ("amends", "completes") and new in ("repeals", "repeals_contrary") and re.search(r"modifi|compl[ée]t|يعدل|يتمم|يكمل", title, re.I) \
                    and not re.search(r"abrog|يلغي|تلغى|إلغاء", title, re.I):
                counts[("held: title says amends/completes", row[0], new)] = counts.get(("held: title says amends/completes", row[0], new), 0) + 1
                continue
            if new == "repeals":
                proof = " ".join(str(x.get("proof") or "") for x in (h, s)).translate(DIGT)
                ev = c.execute("select target_number, target_article from event where rowid=?", (rid,)).fetchone()
                num = str(ev[0] or "").lstrip("0")
                if ev[1] or PART.search(proof) or not FULL.search(proof) or not (num and re.search(rf"(?<!\d)0*{re.escape(num)}(?!\d)", proof)):
                    counts[("held: stronger claim not proven by rule", row[0], new)] = counts.get(("held: stronger claim not proven by rule", row[0], new), 0) + 1
                    continue
        elif v == "NOT_A_CHANGE":
            counts[("held: NOT_A_CHANGE precision 67%", row[0], "-")] = counts.get(("held: NOT_A_CHANGE precision 67%", row[0], "-"), 0) + 1
            continue
        elif v == "WRONG_TARGET":
            ev = c.execute("select target_number, target_year from event where rowid=?", (rid,)).fetchone()
            rtt = str(s.get("right_target") or "").translate(DIGT)
            pairs = set()
            for a_, b_ in re.findall(r"(\d{1,5})\s*[-–/.]\s*(\d{2,4})", rtt):
                for n_, y_ in ((a_, b_), (b_, a_)):
                    if len(y_) == 4 and y_[:2] in ("19", "20"):
                        pairs.add((n_.lstrip("0"), y_))
                    elif len(y_) == 2 and len(n_) <= 4:
                        pairs.add((n_.lstrip("0"), ("19" if int(y_) > 40 else "20") + y_))
            rec = (str(ev[0] or "").lstrip("0"), str(ev[1] or ""))
            if not pairs or rec in pairs:
                counts[("held: target differs only by date or subject", row[0], "-")] = counts.get(("held: target differs only by date or subject", row[0], "-"), 0) + 1
                continue
            new = row[0] + "_unverified"
        if "--final" in sys.argv and third.get(rid) != "AGREE":
            key = f"held: third reading {third.get(rid) or 'missing'}"
            counts[(key, row[0], new)] = counts.get((key, row[0], new), 0) + 1
            continue
        note = f" | V1 {v} (haiku+sonnet{'+third reader' if third.get(rid) == 'AGREE' else ''}): {(s.get('proof') or '')[:200]}"
        applied.append({"rowid": rid, "verdict": v, "old_kind": row[0], "new_kind": new, "target": h["target"], "article": h["article"],
                        "proof": s.get("proof"), "why_sonnet": s.get("why"), "right_target": s.get("right_target")})
        counts[(v, row[0], new)] = counts.get((v, row[0], new), 0) + 1
        if "--dry" not in sys.argv:
            c.execute("update event set kind=?, method=? where rowid=?", (new, (row[1] or "") + note, rid))
    if "--dry" not in sys.argv:
        c.commit()
        with open(os.path.join(HERE, "v1-applied.jsonl"), "w") as f:
            for a in applied:
                f.write(json.dumps(a, ensure_ascii=False) + "\n")
    for k, n in sorted(counts.items(), key=lambda x: -x[1]):
        print(n, *k)
    print("applied:", sum(n for k, n in counts.items() if not str(k[0]).startswith("held")), "held:", sum(n for k, n in counts.items() if str(k[0]).startswith("held")))
    print(f"{len(applied)} corrections {'(dry run)' if '--dry' in sys.argv else 'applied'} -> {os.path.join(D, 'legal_graph.sqlite')}")


if __name__ == "__main__":
    main()
