"""Run one error exercise from the command line (plan AG1-AG3). The Sanad app must be running (SANAD_URL, default http://127.0.0.1:8765).
Usage (from sanad-app/server):
  python -m exercise.run --scenario s1-unpublished-threshold [--lang fr|ar|en] [--models claude,own | rules] [--adviser write|quote]
                         [--repeat K] [--out DIR] [--steps S1,S2]
  python -m exercise.run --inject RUN_DIR --text "..." --to APD,IGE --date 2025-06-12 [--models ...]
Writes runs/<UTC time>-<scenario>-<models>/: ledger.jsonl (hash-chained), state.json, summary.json, brief.md.
--repeat K runs the scenario K times (pass^K: passed in all K runs). The keyword baseline "rules" is NOT AI (backends.py).
"""
import argparse, json, os, sys, time

from .adviser import Adviser
from .backends import Orchestrator
from .brief import write_brief
from .engine import Exercise, HERE

RUNS = os.environ.get("SANAD_EXERCISE_RUNS") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "exercise-runs")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenario"); ap.add_argument("--lang", default="fr"); ap.add_argument("--models", default=None)
    ap.add_argument("--adviser", default="write", choices=["write", "quote"]); ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--out", default=RUNS); ap.add_argument("--steps", default=None)
    ap.add_argument("--inject"); ap.add_argument("--text"); ap.add_argument("--to", default=""); ap.add_argument("--date")
    a = ap.parse_args()
    adv = Adviser()
    if a.inject:
        ex = Exercise.load(a.inject, Orchestrator(a.models), adv)
        s = ex.inject(a.text, [x.strip().upper() for x in a.to.split(",") if x.strip()], a.date)
        write_brief(ex, s); print(json.dumps({k: s[k] for k in ("run_id", "passed", "checks", "chain")}, ensure_ascii=False, indent=1)); return
    path = os.path.join(HERE, "scenarios", a.scenario + ".yaml")
    results = []
    for k in range(a.repeat):
        orch = Orchestrator(a.models)
        label = "+".join(orch.order)
        bm = os.environ.get("SANAD_BEDROCK_MODEL", "")
        if "bedrock" in orch.order and ("sonnet" in bm or "opus" in bm):
            label = label.replace("bedrock", "bedrock-" + ("sonnet" if "sonnet" in bm else "opus"))
        rid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{a.scenario}-{label}-{a.lang}" + (f"-r{k + 1}" if a.repeat > 1 else "")
        ex = Exercise(path, os.path.join(a.out, rid), orch, adv, a.lang, a.adviser)
        try:
            s = ex.run(a.steps.split(",") if a.steps else None)
        except Exception as e:
            print(f"run {k + 1}/{a.repeat} {rid}: ABORTED {type(e).__name__}: {str(e)[:200]}", flush=True)
            s = ex.finish()
        write_brief(ex, s)
        results.append(s)
        print(f"run {k + 1}/{a.repeat} {rid}: passed={s['passed']} checks {sum(c['ok'] for c in s['checks'])}/{len(s['checks'])} "
              f"citations {s['citations']} guard {s['guard']} calls {s['model_calls']} {s['options']} cost ${s['cost_usd']} chain {s['chain']['ok']}", flush=True)
        for c in s["checks"]:
            if not c["ok"]:
                print(f"   FAILED {c['id']}: {c['what']} (got {c['got']})")
    if a.repeat > 1:
        print(f"pass^{a.repeat} = {int(all(r['passed'] for r in results))}; pass^1 rate = {sum(r['passed'] for r in results)}/{a.repeat}")


if __name__ == "__main__":
    sys.exit(main())
