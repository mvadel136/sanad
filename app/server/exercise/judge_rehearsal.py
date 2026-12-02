"""Judge rehearsal (27 Nov 2026): the 10 surprise events written by an independent agent (validation/judge-injects-2026-11-27.json,
written without seeing our expected end states) are injected live, one each, into a COPY of a recorded passing run of their scenario,
as a judge would do on the day. Paid option chosen by SANAD_AGENT_MODELS (Bedrock Haiku while the sandbox lasts).
Usage (from sanad-app/server, inside ../sanad-run): python -m exercise.judge_rehearsal [--only J1,J3]
Writes: data/exercise-runs/<time>-<scenario>-judge-<id>-<lang>/ (copied run + the live step) and validation/judge-rehearsal-<date>.json
"""
import argparse, glob, json, os, shutil, time

from .adviser import Adviser
from .backends import Orchestrator
from .brief import write_brief
from .engine import Exercise, HERE

ROOT = os.path.dirname(os.path.dirname(HERE))
RUNS = os.path.join(ROOT, "data", "exercise-runs")
INJ = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/validation/judge-injects-2026-11-27.json")


def base_run(scenario, lang):
    """Newest PASSED run of the scenario with a paid model, in the inject's language (English injects use the French run)."""
    want = lang if lang in ("fr", "ar") else "fr"
    for d in sorted(glob.glob(os.path.join(RUNS, f"*-{scenario}-bedrock-{want}*")), reverse=True):
        p = os.path.join(d, "summary.json")
        if os.path.exists(p) and json.load(open(p))["passed"] and "judge" not in d:
            return d
    return None


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--only", default=""); ap.add_argument("--tag", default="")
    ap.add_argument("--injects", default=INJ); a = ap.parse_args()
    only = {x.strip() for x in a.only.split(",") if x.strip()}
    out = []
    for j in json.load(open(a.injects, encoding="utf-8")):
        if only and j["id"] not in only:
            continue
        src = base_run(j["scenario"], j["lang"])
        if not src:
            print(j["id"], "no passed base run for", j["scenario"], j["lang"]); continue
        rid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{j['scenario']}-judge{('-' + a.tag) if a.tag else ''}-{j['id'].lower()}-{j['lang']}"
        dst = os.path.join(RUNS, rid)
        shutil.copytree(src, dst)
        st = json.load(open(os.path.join(dst, "state.json"))); st["run_id"] = rid; st["copied_from"] = os.path.basename(src)
        json.dump(st, open(os.path.join(dst, "state.json"), "w"), ensure_ascii=False, indent=1)
        n_steps = len(st["steps"])
        ex = Exercise.load(dst, Orchestrator(), Adviser())
        try:
            s = ex.inject(j["text"], j["to"], j["date"], title={"en": f"Judge event {j['id']}"}, lang=j.get("lang"))
        except Exception as e:
            print(j["id"], "ABORTED", type(e).__name__, str(e)[:150]); s = ex.finish()
        write_brief(ex, s)
        live = ex.st["steps"][n_steps:] if len(ex.st["steps"]) > n_steps else []
        acts = [x for stp in live for art in stp["round1"] + stp["round2"] for x in art["actions"]]
        gaps = [g for stp in live for art in stp["round2"] or stp["round1"] for g in art["gaps"]]
        cits = [c for stp in live for art in stp["round1"] + stp["round2"] for it in art["claims"] + art["actions"] for c in it.get("citations", [])]
        rec = {"id": j["id"], "scenario": j["scenario"], "lang": j["lang"], "run": rid, "to": j["to"], "tests": j["tests"],
               "what_a_good_answer_does": j["what_a_good_answer_does"],
               "actions": {k: sum(1 for x in acts if x["status"] == k) for k in ("ALLOWED", "AWAITING_HUMAN", "BLOCKED_MANDATE", "BLOCKED_ORDER")},
               "blocked": [(x["action"]) for x in acts if x["status"].startswith("BLOCKED")],
               "citations": {k: sum(1 for c in cits if c["status"] == k) for k in ("VERIFIED", "NOT_IN_FORCE_ON_DATE", "NOT_RECEIVED", "STATUS_UNKNOWN")},
               "gaps": [(g["category"], g["gap"][:200]) for g in gaps][:8], "chain_ok": s["chain"]["ok"],
               "assessments": [(art["agent"], art["verdict"], art["assessment"][:400]) for stp in live for art in (stp["round2"] or stp["round1"])],
               "absence_unresolved": [(art["agent"], u.get("where"), str(u.get("statement") or "")[:200], u.get("id"))
                                      for stp in live for art in stp["round2"] for u in art.get("absence_unresolved") or []],
               "max_tokens_stops": s.get("max_tokens_stops"), "parse_failures": s.get("parse_failures"), "checker_unchecked": s.get("checker_unchecked")}
        out.append(rec)
        print(j["id"], rid, "actions", rec["actions"], "citations", rec["citations"], "gaps", len(rec["gaps"]), flush=True)
    p = os.path.expanduser(f"~/Desktop/ai4good-uae-hackathon/validation/judge-rehearsal-{time.strftime('%Y-%m-%d')}{'-' + a.tag if a.tag else ''}.json")
    old = json.load(open(p)) if os.path.exists(p) else []
    json.dump(old + out, open(p, "w"), ensure_ascii=False, indent=1)
    print("written", p)


if __name__ == "__main__":
    main()
