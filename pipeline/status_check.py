"""Regression check for the status engine alone (no model call, free, ~5 s): the 100 point-in-time questions of temporal-eval.json.
For each question, the act named in it is looked up exactly as the agent does (parse_question + act_dates), and
legal_graph.status_at(act, date asked, act_date=date printed in the question) must say "repealed" when a repeal is expected and
must NOT say "repealed" otherwise. Last results: 92 -> 96 -> 98/100 (24 Nov, PHASE-REPORTS phase 13).
Usage: uv run -q --with boto3 --with numpy --with snowballstemmer python status_check.py [--db path/to/legal_graph.sqlite]
"""
import argparse, json, os, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph
from legal_agent import parse_question, act_dates

D = os.path.join(os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte"), "legal_graph.sqlite")


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--db", default=D); a = ap.parse_args()
    con = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    items = json.load(open(os.path.join(HERE, "temporal-eval.json")))
    ok, bad = 0, []
    for it in items:
        acts, when = parse_question(it["q"])
        if not acts:
            bad.append((it["id"], "no act parsed")); continue
        tc, n, y = acts[0]
        ad = act_dates(it["q"]).get((tc, n, y))
        ids = [r[0] for r in con.execute("select act_id from work where type_class=? and number=? and number_year=?", (tc, n, y))]
        sts = {legal_graph.status_at(con, x, when or "2026-11-24", act_date=ad)["status"] for x in ids}
        exp = it["expect_status"]
        good = ("repealed" in sts) if exp == "repealed" else (bool(sts) and "repealed" not in sts)
        ok += good
        if not good:
            bad.append((it["id"], it["kind"], exp, sorted(sts)))
    print(f"status correct {ok}/{len(items)}")
    for b in bad:
        print("  miss", b)


if __name__ == "__main__":
    main()
