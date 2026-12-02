"""Recovery (29 Nov 2026): rebuild the held-out judge-rehearsal aggregate JSON from the 10 completed run folders on disk.

The run of 28 Nov 01:35 UTC finished all 10 K-events but the PC powered off before judge_rehearsal.py wrote its aggregate file
(validation/judge-rehearsal-2026-11-28-heldout.json is 0 bytes). Every run folder is complete, so we reconstruct the same `rec`
records judge_rehearsal.main() would have written, WITHOUT re-running anything (no AWS, no cost). Reproduces the slicing and fields
of judge_rehearsal.py lines ~52-62: live = steps[n_base:], where n_base = step count of the run's `copied_from` base.

Usage (free): python -m exercise.rebuild_heldout_from_disk
"""
import glob, json, os, re

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RUNS = os.path.join(ROOT, "data", "exercise-runs")
INJ = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/validation/judge-injects-heldout-2026-11-28.json")
OUT = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/validation/judge-rehearsal-2026-11-28-heldout.json")

injects = {j["id"]: j for j in json.load(open(INJ))}
out = []
for d in sorted(glob.glob(os.path.join(RUNS, "*judge-heldout-k*")),
                key=lambda p: int(re.search(r"-k(\d+)-", p).group(1))):
    st = json.load(open(os.path.join(d, "state.json")))
    summ = json.load(open(os.path.join(d, "summary.json")))
    kid = "K" + re.search(r"-k(\d+)-", d).group(1)
    j = injects[kid]
    base = st.get("copied_from")
    n_base = len(json.load(open(os.path.join(RUNS, base, "state.json")))["steps"])
    live = st["steps"][n_base:]
    acts = [x for stp in live for art in stp["round1"] + stp["round2"] for x in art["actions"]]
    gaps = [g for stp in live for art in (stp["round2"] or stp["round1"]) for g in art["gaps"]]
    cits = [c for stp in live for art in stp["round1"] + stp["round2"]
            for it in art["claims"] + art["actions"] for c in it.get("citations", [])]
    rec = {"id": kid, "scenario": j["scenario"], "lang": j["lang"], "run": os.path.basename(d),
           "to": j["to"], "tests": j["tests"], "what_a_good_answer_does": j["what_a_good_answer_does"],
           "actions": {k: sum(1 for x in acts if x["status"] == k)
                       for k in ("ALLOWED", "AWAITING_HUMAN", "BLOCKED_MANDATE", "BLOCKED_ORDER")},
           "blocked": [x["action"] for x in acts if x["status"].startswith("BLOCKED")],
           "citations": {k: sum(1 for c in cits if c["status"] == k)
                         for k in ("VERIFIED", "NOT_IN_FORCE_ON_DATE", "NOT_RECEIVED", "STATUS_UNKNOWN")},
           "gaps": [(g["category"], g["gap"][:200]) for g in gaps][:8],
           "chain_ok": (summ.get("chain") or {}).get("ok"),
           "assessments": [(art["agent"], art["verdict"], art["assessment"][:400])
                           for stp in live for art in (stp["round2"] or stp["round1"])]}
    out.append(rec)
    print(kid, rec["lang"], "actions", rec["actions"], "citations", rec["citations"],
          "blocked", rec["blocked"][:2], "chain_ok", rec["chain_ok"], flush=True)

json.dump(out, open(OUT, "w"), ensure_ascii=False, indent=1)
print("\nwritten", OUT, "with", len(out), "records (REBUILT from disk, no model call)")
