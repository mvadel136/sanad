"""HTTP API of the error exercise (plan AG1-AG3), mounted by app.py. Read endpoints are always on; endpoints that start a run, add a live
inject or record a human decision are on only with SANAD_EXERCISE_WRITE=1 (off on a public copy), one job at a time, and every run
has a spending cap (SANAD_EXERCISE_STOP_USD, default $2; only the paid options cost money).
  GET  /api/exercise/scenarios            scenarios with their dated steps and institutions
  GET  /api/exercise/models               model options and whether each is available (never a key)
  GET  /api/exercise/runs                 recorded runs with their result
  GET  /api/exercise/runs/{rid}           one run: steps, assessments, guard verdicts, gaps, pending human decisions, summary
  GET  /api/exercise/runs/{rid}/ledger    ledger records (offset, limit); GET .../verify recomputes the hash chain
  GET  /api/exercise/job                  the running job, if any
  POST /api/exercise/runs                 {scenario, lang, models, adviser} -> starts a run in the background
  POST /api/exercise/runs/{rid}/inject    {text, to: [...], date} -> live event (same run, same chain)
  POST /api/exercise/runs/{rid}/decide    {ref, decision: approved|rejected, by, note}
"""
import glob, json, os, re, threading, time, traceback
from datetime import date as _date

import yaml
from fastapi import APIRouter, Body, HTTPException, Query

from . import ledger as LG
from .adviser import Adviser
from .backends import Orchestrator
from .brief import write_brief
from .engine import Exercise, HERE

RID = re.compile(r"^[0-9]{8}T[0-9]{6}Z-[A-Za-z0-9+\-]+$")


def make_router(base_url):
    r = APIRouter()
    runs = os.environ.get("SANAD_EXERCISE_RUNS") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "exercise-runs")
    os.makedirs(runs, exist_ok=True)
    job = {"lock": threading.Lock(), "cur": None}
    write_on = os.environ.get("SANAD_EXERCISE_WRITE") == "1"

    def scen():
        out = {}
        for p in sorted(glob.glob(os.path.join(HERE, "scenarios", "*.yaml"))):
            s = yaml.safe_load(open(p, encoding="utf-8"))
            out[s["id"]] = s
        return out

    def rdir(rid):
        if not RID.match(rid) or not os.path.isdir(os.path.join(runs, rid)):
            raise HTTPException(404, "unknown run")
        return os.path.join(runs, rid)

    def need_write():
        if not write_on:
            raise HTTPException(403, "starting runs is switched off on this server (recorded runs can be read)")

    def background(fn, desc):
        if not job["lock"].acquire(blocking=False):
            raise HTTPException(429, "another exercise job is running; try again when it ends")
        job["cur"] = {"what": desc, "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "state": "running"}

        def go():
            try:
                fn(); job["cur"]["state"] = "done"
            except Exception as e:
                job["cur"].update(state="failed", error=f"{type(e).__name__}: {e}"[:400]); traceback.print_exc()
            finally:
                job["cur"]["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()); job["lock"].release()
        threading.Thread(target=go, daemon=True).start()

    @r.get("/api/exercise/scenarios")
    def scenarios():
        cfg = yaml.safe_load(open(os.path.join(HERE, "institutions.yaml"), encoding="utf-8"))["institutions"]
        return {"write": write_on, "institutions": {k: {"name": v["name"], "kind": v["kind"], "may": v["may"], "basis": v.get("basis", []),
                                                         "role": " ".join(v["role"].split())} for k, v in cfg.items()},
                "action_labels": yaml.safe_load(open(os.path.join(HERE, "institutions.yaml"), encoding="utf-8")).get("action_labels", {}),
                "scenarios": [{"id": s["id"], "title": s["title"], "summary": s.get("summary"), "institutions": s["institutions"],
                               "steps": [{"id": x["id"], "date": x["date"], "to": x["to"], "title": x.get("title"), "inject": x["inject"]} for x in s["steps"]],
                               "expected": [{"id": e["id"], "what": e.get("what")} for e in s.get("expected", [])]} for s in scen().values()]}

    @r.get("/api/exercise/models")
    def models():
        return {"order": Orchestrator().order, "options": Orchestrator().status(), "write": write_on}

    @r.get("/api/exercise/runs")
    def list_runs():
        out = []
        for d in sorted(glob.glob(os.path.join(runs, "*", "summary.json")), reverse=True)[:200]:
            s = json.load(open(d, encoding="utf-8"))
            out.append({"run_id": s["run_id"], "scenario": s["scenario"], "lang": s["lang"], "passed": s["passed"],
                        "checks": [sum(c["ok"] for c in s["checks"]), len(s["checks"])], "options": s["options"], "cost_usd": s["cost_usd"],
                        "chain_ok": s["chain"]["ok"], "steps": s["steps"]})
        return {"runs": out}

    @r.get("/api/exercise/runs/{rid}")
    def get_run(rid: str):
        d = rdir(rid)
        st = json.load(open(os.path.join(d, "state.json"), encoding="utf-8"))
        sm = json.load(open(os.path.join(d, "summary.json"), encoding="utf-8")) if os.path.exists(os.path.join(d, "summary.json")) else None
        return {"state": {k: st[k] for k in ("run_id", "scenario", "lang", "adviser_mode", "steps", "pending_human", "decisions", "adviser", "evidence", "started_utc")
                          if k in st} | {"scripted": st.get("scripted", [])}, "summary": sm}

    @r.get("/api/exercise/runs/{rid}/ledger")
    def get_ledger(rid: str, offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=1000)):
        recs = LG.records(os.path.join(rdir(rid), "ledger.jsonl"))
        return {"total": len(recs), "records": recs[offset:offset + limit]}

    @r.get("/api/exercise/runs/{rid}/verify")
    def verify_run(rid: str):
        return LG.verify_anchored(os.path.join(rdir(rid), "ledger.jsonl"), rid)

    @r.get("/api/exercise/job")
    def get_job():
        return {"job": {k: v for k, v in (job["cur"] or {}).items()}, "busy": job["lock"].locked()}

    @r.post("/api/exercise/runs")
    def start(payload: dict = Body(...)):
        need_write()
        sc = scen().get(payload.get("scenario"))
        if not sc:
            raise HTTPException(400, "unknown scenario")
        lang = payload.get("lang") if payload.get("lang") in ("fr", "ar", "en") else "fr"
        mods = str(payload.get("models") or os.environ.get("SANAD_AGENT_MODELS", "bedrock,claude,openai,own"))
        orch = Orchestrator(mods)
        if not any(o["available"] for o in orch.status()):
            raise HTTPException(503, {"msg": "no model option is available", "options": orch.status()})
        rid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + f"-{sc['id']}-{'+'.join(orch.order)}-{lang}"
        mode = "quote" if payload.get("adviser") == "quote" else "write"

        def go():
            ex = Exercise(os.path.join(HERE, "scenarios", sc["id"] + ".yaml"), os.path.join(runs, rid), orch, Adviser(base_url), lang, mode)
            write_brief(ex, ex.run())
        background(go, f"run {rid}")
        return {"run_id": rid, "state": "started"}

    @r.post("/api/exercise/runs/{rid}/inject")
    def inject(rid: str, payload: dict = Body(...)):
        need_write()
        d = rdir(rid)
        text, date = str(payload.get("text") or "").strip(), str(payload.get("date") or "")
        try:
            ok_date = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", date)) and bool(_date.fromisoformat(date))
        except ValueError:
            ok_date = False
        if not (10 <= len(text) <= 1500) or not ok_date:
            raise HTTPException(400, "text (10-1500 characters) and date (YYYY-MM-DD) are required")
        if not isinstance(payload.get("to"), list):
            raise HTTPException(400, "'to' must be a list of institution ids")
        to = [str(x).strip().upper() for x in payload["to"]][:6]
        orch = Orchestrator(payload.get("models"))

        def go():
            ex = Exercise.load(d, orch, Adviser(base_url))
            write_brief(ex, ex.inject(text, to, date, lang=payload.get("lang") if payload.get("lang") in ("en", "fr", "ar") else None))
        background(go, f"inject into {rid}")
        return {"run_id": rid, "state": "started"}

    @r.post("/api/exercise/runs/{rid}/decide")
    def decide(rid: str, payload: dict = Body(...)):
        need_write()
        if not job["lock"].acquire(blocking=False):
            raise HTTPException(429, "an exercise job is running; record the decision when it ends")
        try:
            ex = Exercise.load(rdir(rid), Orchestrator("rules"), Adviser(base_url))
            try:
                d = ex.decide(str(payload.get("ref", "")), str(payload.get("decision", "")), str(payload.get("by", "")), str(payload.get("note", "")))
            except ValueError as e:
                raise HTTPException(400, str(e))
            write_brief(ex, ex.finish())
            return d
        finally:
            job["lock"].release()

    return r
