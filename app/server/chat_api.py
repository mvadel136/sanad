"""POST /api/chat (plan step F4, 25 Nov 2026): the conversation endpoint of Sanad.
Body: {"messages": [{"role": "user"|"assistant", "content": "..."}...], "ui": "ar"|"fr"|"en"}; the last message is the user's.
Order: follow-up rewritten into a standalone question (shown back as "understood") -> prepared answer if the SAME question was prepared
(exact match rule of /api/ask, 0 wrong matches measured) -> otherwise the full checked pipeline (legal_agent.run through llm.py).
One answer at a time (busy -> 429); a hard spending stop on the project ledger; every exchange logged locally (data/chat-log.jsonl),
never sent anywhere. The model provider is chosen by SANAD_LLM (llm.py); without one configured the endpoint says so (503).
"""
import json, os, threading, time

from fastapi import APIRouter, Body, HTTPException

CHAT_LOCK = threading.Lock()
_R = {}
STOP_USD = float(os.environ.get("SANAD_CHAT_STOP_USD", "2300"))


def make_router(PIPE, bank_match, source_info, ask_lock, cited_status=None):
    import sys
    sys.path.insert(0, PIPE)
    r = APIRouter()
    log_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "chat-log.jsonl")
    ledger = os.path.join(PIPE, "ledger.jsonl")

    def spent():
        st = os.stat(ledger)
        if _R.get("led_m") != st.st_mtime:
            _R["led"] = sum(json.loads(l).get("cost_usd", 0) for l in open(ledger) if l.strip()); _R["led_m"] = st.st_mtime
        return _R["led"]

    def over_budget():
        """1 Dec (review pass 2): may the chat still spend? THIS machine's share of the owner's key (spend.py, rows by host; recomputed
        when the ledger changes, so rows merged from the other machine never pause it), lowered by the session allowance
        SANAD_CHAT_BUDGET_USD (start_app.sh BUDGET); the old absolute SANAD_CHAT_STOP_USD only when no budget file exists."""
        st = os.stat(ledger)
        if _R.get("ob_m") != st.st_mtime:
            import spend
            try:
                b = spend.load_budget()
                if b:
                    own, lim = spend.own_and_limit(ledger, b)
                    _R.setdefault("own0", own)
                    if os.environ.get("SANAD_CHAT_BUDGET_USD"):
                        lim = min(lim, _R["own0"] + float(os.environ["SANAD_CHAT_BUDGET_USD"]))
                    _R["ob"] = own >= lim
                else:
                    _R["ob"] = spent() >= STOP_USD
            except RuntimeError as e:
                print("chat: budget check refused:", e, flush=True); _R["ob"] = True
            _R["ob_m"] = st.st_mtime
        return _R["ob"]

    def load():
        if "R" not in _R:
            import ask, legal_agent
            rows, V = ask.load()
            _R["R"] = (legal_agent.Gazette(dense=os.environ.get("SANAD_PAGE_DENSE", "bge") != "bge"), rows, V, ask.BM25([x[5] for x in rows]))
        return _R["R"]

    def ready():
        if _R.get("down_until", 0) > time.time():
            return False
        p = os.environ.get("SANAD_LLM", "bedrock")
        if p == "bedrock" and not (os.environ.get("AWS_SHARED_CREDENTIALS_FILE") or os.environ.get("AWS_ACCESS_KEY_ID")):
            return False
        if p == "anthropic" and not os.environ.get("ANTHROPIC_API_KEY"):
            return False
        if time.time() - _R.get("probe_t", 0) > 300:
            import llm
            ok, why = llm.probe()
            _R["probe_t"], _R["probe_ok"] = time.time(), ok
            if not ok:
                print(f"chat: provider {p} not reachable: {why}", flush=True)
        return _R.get("probe_ok", False)

    def log(row):
        os.makedirs(os.path.dirname(log_path), exist_ok=True)
        with open(log_path, "a") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def prepared(hit, score, msg, q, masked, rcost, t0, payload, turns):
        out = {"mode": "prepared", "asked": msg, "understood": q, "answer": hit["answer"], "sources": [source_info(x) for x in hit["sources"]],
               "status_lines": hit.get("status_lines", []), "verify": hit["verify"], "model": hit.get("model"), "ts": hit.get("ts"),
               "id": hit.get("id"), "match": round(score, 2), "bank": hit.get("bank"), "notes": _cur_notes(hit), "masked": masked, "cost_usd": rcost,
               "total_s": round(time.time() - t0, 1)}
        log({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ui": payload.get("ui"), "turns": turns, "masked": masked, "asked": msg,
             "understood": q, "mode": "prepared", "verify_ok": out["verify"].get("ok"), "refused": None, "cost_usd": rcost, "total_s": out["total_s"]})
        return out

    def _cur_notes(hit):
        import chat as C
        return [n for n in (C.old_currency_note(hit),) if n]

    @r.get("/api/chat/status")
    def chat_status():
        return {"available": ready(), "provider": os.environ.get("SANAD_LLM", "bedrock"), "busy": CHAT_LOCK.locked()}

    @r.post("/api/chat")
    def chat(payload: dict = Body(...)):
        msgs = [m for m in (payload.get("messages") or []) if isinstance(m, dict) and isinstance(m.get("content"), str)]
        if not msgs or msgs[-1].get("role") != "user" or not (2 <= len(msgs[-1]["content"].strip()) <= 800):
            raise HTTPException(400, "the last message must be the user's question (2-800 characters)")
        paused = ready() and over_budget()
        if paused or not ready():
            import chat as C
            msg, masked = C.scrub(msgs[-1]["content"].strip())
            hit, score, close = bank_match(msg, near=True, strict=len(msgs) > 1)
            if hit:
                return prepared(hit, score, msg, msg, masked, 0.0, time.time(), payload, len(msgs))
            raise HTTPException(503, {"msg": ("the AI assistant is paused: spending limit reached; the search without AI still works" if paused
                                              else "the AI assistant is not connected on this server; the search without AI still works"),
                                      "close": close, "masked": masked})
        if not CHAT_LOCK.acquire(timeout=1):
            raise HTTPException(429, "the assistant is answering another question; try again in a minute")
        try:
            import chat as C
            from answer_bank import refused
            msg, masked = C.scrub(msgs[-1]["content"].strip())
            hist = [{"role": m.get("role"), "content": C.scrub(m["content"])[0]} for m in msgs[:-1]][-6:]
            t0 = time.time()
            q, rcost = C.rewrite(hist, msg)
            hit, score = bank_match(q)
            if hit:
                return prepared(hit, score, msg, q, masked, rcost, t0, payload, len(msgs))
            else:
                t = C.legal_agent.run(q, *load(), retrieval_lock=ask_lock, style=C.legal_agent.answer_style(q))
                t["notes"] = [n for n in (C.old_currency_note(t),) if n]
                out = {"mode": "ai", "asked": msg, "understood": q, "answer": t["answer"], "sources": [source_info(x) for x in t["sources"]],
                       "status_lines": cited_status(t) if cited_status else t.get("status_lines", []), "verify": t["verify"], "refused": refused(t["answer"]), "notes": t["notes"],
                       "model": t["model"], "masked": masked, "cost_usd": round(t["cost_usd"] + rcost, 5), "total_s": round(time.time() - t0, 1)}
            os.makedirs(os.path.dirname(log_path), exist_ok=True)
            with open(log_path, "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "ui": payload.get("ui"), "turns": len(msgs), "masked": masked,
                                    "asked": msg, "understood": q, "mode": out["mode"], "verify_ok": out["verify"].get("ok"),
                                    "refused": out.get("refused"), "cost_usd": out["cost_usd"], "total_s": out["total_s"]}, ensure_ascii=False) + "\n")
            return out
        except HTTPException:
            raise
        except Exception as e:
            m = f"{type(e).__name__}: {e}"
            if any(k in m for k in ("ExpiredToken", "UnrecognizedClient", "credentials", "Credentials", "AccessDenied", "401", "403",
                                    "URLError", "timed out", "Connection", "KeyError: 'ANTHROPIC_API_KEY'")):
                _R["down_until"] = time.time() + 300
                raise HTTPException(503, "the AI assistant is not connected right now; the search without AI still works")
            raise HTTPException(500, "the assistant could not answer this question; the search without AI still works")
        finally:
            CHAT_LOCK.release()

    return r
