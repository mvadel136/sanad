"""V2 adoption, incremental (27 Nov 2026): replace ONLY the 'sonnet-article' change events of a legal_graph.sqlite with those built from
the current amend-extract.jsonl, using legal_graph.py's own conversion rules (same kinds, partial repeals, "abrogeant et remplaçant" =
repeal, unverified repeals), and leave every other table and event untouched (act merges, unlinked pairs, act dates, rule events).
Why not a full rebuild: a staged rebuild from legal_graph.py onward (stage_rebuild.sh) is not comparable with the live data when the
act-index step is skipped (merges and findings paths), so the safe adoption is to swap only what changed.
Then run, on the same copy: event_check.py (re-marks unverified/uncertain events), fill_event_dates.py (dates undated events).
Usage: SANAD_DATA=<copy dir> python3 -I reimport_sonnet_events.py      (refuses to run on the live folder unless --live)
"""
import json, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph as LGM

LIVE = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")


def main():
    D = LGM.D
    if os.path.realpath(D) == os.path.realpath(LIVE) and "--live" not in sys.argv:
        sys.exit("refusing to change the live folder: set SANAD_DATA to a copy (or pass --live after measuring)")
    c = sqlite3.connect(os.path.join(D, "legal_graph.sqlite"))
    before = c.execute("select count(*) from event where method like 'sonnet-article%'").fetchone()[0]
    c.execute("delete from event where method like 'sonnet-article%'")
    k = 0
    logs = [os.path.join(HERE, "amend-extract.jsonl")]
    if "--union-with" in sys.argv:
        logs.append(sys.argv[sys.argv.index("--union-with") + 1])
    seen = set()
    rows = []
    for lp in logs:
        for line in open(lp):
            x = json.loads(line)
            for op in x["ops"]:
                if not isinstance(op, dict) or "confidence" not in op:
                    continue
                key = (x["act_id"], op.get("operation"), op.get("target_class"), str(op.get("target_number_n")), str(op.get("target_year")),
                       str(op.get("article")), re.sub(r"\s+", " ", str(op.get("quote") or ""))[:120])
                if key in seen:
                    continue
                seen.add(key); rows.append((x, op))
    for x, op in rows:
        pub = c.execute("select date from work where act_id=?", (x["act_id"],)).fetchone()
        if True:
            kind = {"repeal": "repeals", "modify": "amends", "replace": "amends", "insert": "completes", "complete": "completes"}.get(op.get("operation"), "amends")
            qn = re.sub(r"[-‐]\s*\n\s*", "", op.get("quote") or "").translate(LGM.DIGT)
            if kind == "repeals" and re.search(r"en ce qui concerne|pour ce qui concerne|dispositions relatives|en tant qu.|المتعلقة ب|المتعلق ب|فيما يخص|فيما يتعلق|في ما يتعلق", qn, re.I):
                kind = "repeals_contrary"
            elif kind == "repeals" and re.search(r"contrair|المخالفة|المنافية|المخالف", qn, re.I):
                kind = "repeals_contrary"
            elif kind == "repeals" and not re.search(r"abrog|rapport[ée]|annul|يلغ|تلغ|ألغ|يُلغ|إلغاء", qn, re.I) \
                    and not LGM.repeal_verb_before(c, x["act_id"], qn):
                kind = "amends"
            elif kind == "repeals" and not (op.get("target_number_n") and re.search(rf"(?<!\d)0*{re.escape(str(op.get('target_number_n')))}(?!\d)", qn)):
                kind = "repeals_unverified"
            if kind in ("amends", "completes") and not op.get("article"):
                mr = LGM.REPLACE.search(qn)
                if mr and not re.match(r"\s*(?:certaines|quelques|les\s+dispositions\s+de\s+l|l[’']article|les\s+articles|بعض|المادة|المواد|ترتيبات\s+المادة|أحكام\s+المادة)", qn[mr.end():mr.end() + 40], re.I) \
                        and op.get("target_number_n") and re.search(rf"(?<!\d)0*{re.escape(str(op.get('target_number_n')))}(?!\d)", qn[mr.end():]):
                    kind = "repeals"
            eff = op.get("effective") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(op.get("effective"))) else (pub[0] if pub else None)
            td = op.get("target_date") if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(op.get("target_date"))) else None
            c.execute("insert into event values (?,?,?,?,?,?,?,?,?,?,?)", (kind, x["act_id"], op.get("target_class"), op.get("target_number_n"),
                      op.get("target_year"), str(op["article"]) if op.get("article") else None, eff,
                      json.dumps({"quote": op.get("quote")}, ensure_ascii=False)[:600], op["confidence"], "sonnet-article", td)); k += 1
    c.commit()
    print(f"sonnet-article events: {before} removed, {k} imported from {', '.join(os.path.basename(l) for l in logs)} -> {os.path.join(D, 'legal_graph.sqlite')}")


if __name__ == "__main__":
    main()
