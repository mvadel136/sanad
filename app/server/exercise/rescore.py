"""Re-score every recorded run with the current score.py (27 Nov 2026: check E9 now counts the FINAL assessments; round-1 citations
without evidence are looked up between rounds and reported as invented_round1). The ledger is not touched (its anchor stays valid);
summary.json is rewritten and the previous result is kept in summary.json's "previous" field, so nothing is hidden.
Usage (from sanad-app/server): python -m exercise.rescore
"""
import glob, json, os

import yaml

from .engine import HERE
from .ledger import verify
from .score import score_run

RUNS = os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "exercise-runs")


def main():
    changed = 0
    for sp in sorted(glob.glob(os.path.join(RUNS, "*", "state.json"))):
        d = os.path.dirname(sp)
        st = json.load(open(sp, encoding="utf-8"))
        sc = yaml.safe_load(open(os.path.join(HERE, st["scenario_path"]), encoding="utf-8"))
        old_p = os.path.join(d, "summary.json")
        old = json.load(open(old_p, encoding="utf-8")) if os.path.exists(old_p) else {}
        new = score_run(st, sc, os.path.join(d, "ledger.jsonl"))
        ok, n, bad, head = verify(os.path.join(d, "ledger.jsonl"))
        new["chain"] = dict(old.get("chain") or {}, ok=ok, records=n, first_bad=bad, head=head)
        if old and (old.get("passed") != new["passed"] or [c["ok"] for c in old.get("checks", [])] != [c["ok"] for c in new["checks"]]):
            changed += 1
            print(f"{os.path.basename(d)}: passed {old.get('passed')} -> {new['passed']}")
        new["previous"] = {k: old.get(k) for k in ("passed", "checks") if k in old} | {"rescored": "27 Nov 2026: E9 on final assessments"}
        json.dump(new, open(old_p, "w"), ensure_ascii=False, indent=1)
    print(f"runs re-scored; result changed for {changed}")


if __name__ == "__main__":
    main()
