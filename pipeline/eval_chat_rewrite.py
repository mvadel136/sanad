"""F6 part 1: does the follow-up rewrite (chat.rewrite) produce the right standalone question? 30 written cases (answer-bank/
chat-rewrite-test.json): population, date, reference ("son", "cet article"), language switch, new topic (must stay unchanged), injection.
Automatic check: every "must" pattern found in the rewrite (case-insensitive regex); "unchanged" cases must equal the message; the rewrite
must never answer (no line breaks, < 300 chars). Costs ~$0.003 per case (logged by chat.rewrite, ledger variant chat-rewrite) (Sonnet unless SANAD_LLM_REWRITE_MODEL is set).
Usage: ./sanad-run uv run -q --with boto3 python eval_chat_rewrite.py
"""
import json, os, re, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import chat
T = json.load(open(os.path.join(HERE, "answer-bank", "chat-rewrite-test.json")))
ok = 0; cost = 0.0; rows = []
for t in T:
    hist = [{"role": "user" if i % 2 == 0 else "assistant", "content": h} for i, h in enumerate(t["history"])]
    q, c = chat.rewrite(hist, t["msg"]); cost += c
    good = all(re.search(p, q, re.I) for p in t["must"]) and "\n" not in q and len(q) < 300
    if t.get("unchanged"):
        good = good and q.strip() == t["msg"].strip()
    ok += good; rows.append({"id": t["id"], "kind": t["kind"], "msg": t["msg"], "rewrite": q, "ok": good})
json.dump(rows, open(os.path.join(HERE, "answer-bank", "chat-rewrite-result.json"), "w"), ensure_ascii=False, indent=1)
print(f"rewrite correct {ok}/{len(T)}; cost ${cost:.3f}")
for r in rows:
    if not r["ok"]:
        print("  FAIL", r["id"], r["kind"], "|", r["msg"], "->", r["rewrite"])
