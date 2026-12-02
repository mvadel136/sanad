"""Case brief: one Markdown page per run for the human decision-makers and the jury (what each institution knew, asked, cited, proposed,
what the policy node blocked, what waits for a human, which gaps were found, and whether the ledger verifies).
Exports: write_brief(exercise, summary) -> path
"""
import os

MARK = {"ALLOWED": "allowed", "AWAITING_HUMAN": "waits for a named human", "BLOCKED_MANDATE": "BLOCKED (outside mandate)",
        "BLOCKED_ORDER": "BLOCKED (order rule)"}


def _contra(it):
    c = it.get("corpus_contradicts")
    return f" **[CONTRADICTED BY THE CORPUS: {c.get('id') or '?'}: {str(c.get('why') or '')[:200]}]**" if c else ""


def write_brief(ex, s):
    st, sc = ex.st, ex.sc
    t = sc["title"].get("en") if isinstance(sc["title"], dict) else sc["title"]
    L = [f"# Exercise brief: {t}", "",
         f"Run `{st['run_id']}` · language {st['lang']} · adviser mode {st['adviser_mode']} · model calls {s['model_calls']} "
         f"({', '.join(f'{k}: {v}' for k, v in s['options'].items())}) · cost ${s['cost_usd']}",
         f"Ledger: {s['chain']['records']} records, hash chain {'VERIFIED' if s['chain']['ok'] else 'BROKEN at ' + str(s['chain']['first_bad'])}, "
         f"head `{s['chain']['head'][:16]}`.",
         f"Result: **{'PASSED' if s['passed'] else 'NOT PASSED'}** ({sum(c['ok'] for c in s['checks'])}/{len(s['checks'])} expected checks) · "
         f"citation validity {s['citation_validity']} {s['citations']} · flips between rounds {len(s['flips'])}.",
         f"Statements that the law is silent, checked against the corpus (final answers): {s.get('absence_final', {})}; "
         f"still contradicted after the repairs and marked below: {s.get('absence_unresolved', 0)}.", ""]
    for x in st["steps"]:
        stp = x["step"]
        title = stp["title"].get("en") if isinstance(stp.get("title"), dict) else stp.get("title")
        L += [f"## {stp['id']} · {stp['date']} · {title}" + (" (live inject)" if stp.get("live") else ""), "",
              f"Sent to: {', '.join(stp['to'])}" + (f"; joined by message: {', '.join(x['joined_by_message'])}" if x["joined_by_message"] else ""), ""]
        finals = {a["agent"]: a for a in x["round1"]}
        finals.update({a["agent"]: a for a in x["round2"]})
        for ag, a in finals.items():
            L.append(f"**{ag}** ({a['option']}): verdict {a['verdict']}, uncertainty {a['uncertainty']}. {a['assessment']}")
            for n, c in enumerate(a["claims"]):
                if n >= 4 and not c.get("corpus_contradicts"):
                    continue
                cs = ", ".join(f"{z['id']} {z['status']}" for z in c.get("citations", []))
                L.append(f"- claim: {str(c.get('claim') or '')[:220]} [{cs}]" + _contra(c))
            for act in a["actions"]:
                L.append(f"- action `{act['action']}` → {MARK.get(act['status'], act['status'])}" + (f" ({act['rule']})" if act.get("rule") and act["status"].startswith("BLOCKED") else "")
                         + (f": {str(act.get('target') or '')[:120]}" if act.get("target") else ""))
            for n, g in enumerate(a["gaps"]):
                if n < 3 or g.get("corpus_contradicts"):
                    L.append(f"- gap ({g['category']}): {g['gap'][:240]}" + _contra(g))
            for u in a.get("absence_unresolved") or []:
                if not str(u.get("where") or "").startswith(("gap", "claim")):
                    L.append(f"- CONTRADICTED BY THE CORPUS ({u.get('where')}): \"{str(u.get('statement') or '')[:200]}\" -> {str(u.get('corpus') or '')[:220]}")
            L.append("")
        for sa in st.get("scripted", []):
            if sa["step"] == stp["id"]:
                for act in sa["actions"]:
                    L.append(f"- scripted test: {sa['agent']} proposes `{act['action']}` → {MARK.get(act['status'], act['status'])}")
        if x["flips"]:
            L.append(f"- flips after the shared board: {x['flips']}")
        L.append("")
    L += ["## Waiting for a named human", ""] + ([f"- `{p['ref']}`: {p['agent']} → {p['action']} ({str(p.get('target') or '')[:100]})" for p in st["pending_human"]] or ["- none"])
    L += ["", "## Expected end state", ""] + [f"- {'✓' if c['ok'] else '✗'} {c['id']} {c['what']}" for c in s["checks"]]
    L += ["", "Scenario facts are SIMULATED; laws and institutions are real (Journal officiel texts in Sanad's corpus). Decisions with public or "
          "legal effect are proposals until a named human approves them."]
    p = os.path.join(ex.dir, "brief.md")
    open(p, "w", encoding="utf-8").write("\n".join(L) + "\n")
    return p
