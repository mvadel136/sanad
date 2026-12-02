"""Sanad chat (plan step F4, 25 Nov 2026): one message of a conversation -> one checked answer.
Flow, following RESEARCH-CHAT-RAG-2026-11-25.md (MTRAG / MTRAG-UN, GOV.UK Chat, Magesh et al. 2024):
  1. the follow-up is rewritten into ONE standalone question from the last 3 turns only (never the whole transcript), with a small
     model; the rewrite is shown to the user ("I understood: ...") so a wrong reading is visible and can be corrected;
  2. the caller tries the prepared answers (exact match only, 0 wrong matches measured) before this module runs;
  3. legal_agent.run: hybrid retrieval, status engine on the date asked, answer only from the texts, refusal when unsupported,
     number check against the sources, full trace;
  4. fixed rules after the model (no AI): amounts in texts older than 2018 are in old ouguiya (10 MRO = 1 MRU since 1 Jan 2018);
     an answer whose number check failed is flagged, never hidden.
"""
import re, time

import legal_agent, llm
import currency

REWRITE = """You rewrite the LAST user message of a conversation about Mauritanian law into ONE standalone question.
Rules: same language as the last message (Arabic, French or English); resolve "it", "this law", "and for civil servants?", "and in 2015?"
using ONLY the earlier turns; keep every number, date, act number and place exactly; never answer; never add facts; if the last message is
already standalone or starts a new topic, return it unchanged. Output only the question, nothing else."""
CUR = re.compile(r"\b(UM|MRO|ouguiyas?|أوقية|اوقية)\b", re.I)
_PII = [(re.compile(r"(?<!\d)\d{10}(?!\d)"), "[NNI]"), (re.compile(r"(?:\+?222[\s.-]?)?(?<!\d)[234]\d(?:[\s.-]?\d{2}){3}(?!\d)"), "[TEL]"),
        (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[EMAIL]"), (re.compile(r"\b[A-Z]{2}\d{2}(?:\s?[A-Z0-9]{4}){3,7}\b"), "[IBAN]")]


def scrub(text):
    """Text with personal identifiers masked, and the count of masks (shown to the user: 'we removed 1 ID number')."""
    n = 0
    t = (text or "").translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")) if re.search(r"[٠-٩]", text or "") else (text or "")
    for rx, tag in _PII:
        t, k = rx.subn(tag, t); n += k
    return t, n


def rewrite(history, msg):
    """history: [{"role": "user"|"assistant", "content": str}] before msg. Returns (standalone question, cost)."""
    turns = [h for h in history if h.get("content")][-6:]
    if not turns:
        return msg, 0.0
    conv = "\n".join(f"{'USER' if h['role'] == 'user' else 'ASSISTANT'}: {h['content'][:1200]}" for h in turns)
    out = llm.complete(REWRITE, f"CONVERSATION:\n{conv}\n\nLAST USER MESSAGE: {msg}\n\nSTANDALONE QUESTION:", max_tokens=200,
                       model=__import__("os").environ.get("SANAD_LLM_REWRITE_MODEL") or None)
    lines = [l.strip().strip('"«»').strip() for l in out["text"].strip().split("\n") if l.strip()]
    q = lines[-1] if lines else ""
    with open(__import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "ledger.jsonl"), "a") as f:
        f.write(__import__("json").dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "chat-rewrite", "model": out["model"],
                                          "page": msg[:60], "in": out["in"], "out": out["out"], "cost_usd": out["cost_usd"], "latency_s": out["latency_s"]}) + "\n")
    return (q if 3 <= len(q) <= 600 else msg), out["cost_usd"]


def old_currency_note(trace):
    """The answer gives an amount -> say in which currency each cited text states its amounts (DF2 F5: currency.py, all source kinds, keyed
    on the cited ACT's year when known, else the issue's year; CFA before the ouguiya, old UM before 2018, first half of 2018 ambiguous)."""
    a = trace.get("answer") or ""
    if not CUR.search(a) and not currency.MONEY.search(a) and not re.search(r"\d[\d .]*\s*(UM|MRO)", a):
        return None
    eras = []
    srcs = trace.get("sources") or []
    cited = {int(x) for x in re.findall(r"\[(\d{1,2})(?=\s*[\],،:;])", a)}
    for s in [srcs[i - 1] for i in sorted(cited) if 1 <= i <= len(srcs) and isinstance(srcs[i - 1], dict)]:
        m = re.search(r"-((?:19|20)\d{2})$", s.get("act") or "") or re.search(r"jo-+(\d{4})", s.get("source") or "")
        if not m:
            continue
        y = int(m.group(1))
        e = ("CFA" if y < 1973 else "UM_OLD" if 1973 < y < 2018 else "UM_AMBIGUOUS" if y == 2018 else None if y > 2018 else "CFA_OR_UM")
        if e and e not in eras:
            eras.append(e)
    eras = [x for e in eras for x in (("CFA", "UM_OLD") if e == "CFA_OR_UM" else (e,))]
    eras = list(dict.fromkeys(eras))
    if not eras:
        return None
    return {lang: " ".join(currency.note(e, lang) for e in eras) for lang in ("fr", "ar", "en")}


def answer(history, msg, R, retrieval_lock=None):
    """R = (G, rows, V, bm) loaded once by the caller. Returns the trace of legal_agent.run plus the chat fields."""
    t0 = time.time()
    q, rcost = rewrite(history, msg)
    t = legal_agent.run(q, *R, retrieval_lock=retrieval_lock)
    t["asked"], t["understood"], t["rewrite_cost_usd"] = msg, q, rcost
    t["notes"] = [n for n in (old_currency_note(t),) if n]
    t["total_s"] = round(time.time() - t0, 1)
    return t
