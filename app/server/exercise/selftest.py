"""Selftest of the exercise layer (plan AG3): no model, no network, a few seconds. Exit code 0 only if every check holds.
  1. ledger: a fresh chain verifies; changing one character, deleting a record, inserting one or swapping two all break it;
  2. guard: out-of-mandate -> BLOCKED_MANDATE; transfer before the APD is informed -> BLOCKED_ORDER (R1); one value while the editions
     disagree -> BLOCKED_ORDER until the official text is confirmed (R2); public-effect action -> AWAITING_HUMAN (R3); citations:
     invented id -> NOT_RECEIVED, text not yet published on the date -> NOT_IN_FORCE_ON_DATE unless the claim says so (R4);
  3. every recorded run (data/exercise-runs/*): its hash chain verifies and its summary recomputes from its own state and ledger.
Usage (from sanad-app/server): python -m exercise.selftest [--runs DIR]
"""
import argparse, glob, json, os, re, shutil, sys, tempfile

import yaml

from .engine import HERE, parse_json
from .guard import Guard, Done
from .ledger import Ledger, verify
from .score import score_run

FAILS = []


def ok(cond, what):
    print(("PASS " if cond else "FAIL ") + what)
    if not cond:
        FAILS.append(what)


def ledger_tests():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "l.jsonl")
    L = Ledger(p, "t")
    for i in range(6):
        L.write("chat", "A", {"i": i, "text": f"record {i}"})
    ok(verify(p)[0], "ledger: a fresh chain of 6 records verifies")
    lines = open(p).read().splitlines()

    def broken(new):
        q = os.path.join(d, "x.jsonl"); open(q, "w").write("\n".join(new) + "\n"); return not verify(q)[0]
    ok(broken([lines[0], lines[1], lines[2].replace("record 2", "record 9")] + lines[3:]), "ledger: one changed character breaks the chain")
    ok(broken(lines[:2] + lines[3:]), "ledger: a deleted record breaks the chain")
    ok(broken(lines[:3] + [lines[3]] + lines[3:]), "ledger: an inserted (duplicated) record breaks the chain")
    ok(broken(lines[:2] + [lines[3], lines[2]] + lines[4:]), "ledger: two swapped records break the chain")
    L2 = Ledger(p, "t"); L2.write("chat", "A", {"i": 6})
    ok(verify(p)[0] and verify(p)[1] == 7, "ledger: a re-opened run continues the same chain (live inject)")
    shutil.rmtree(d)


def review_tests():
    """The 27 Nov review's findings, each turned into a test."""
    import json as _j
    from . import ledger as LG
    from .guard import says_not_in_force, _norm_id
    from .adviser import _nums
    from .engine import clean_artifact
    d = tempfile.mkdtemp(); os.environ["SANAD_EXERCISE_ANCHORS"] = os.path.join(d, "anchors.jsonl"); LG.ANCHORS = os.environ["SANAD_EXERCISE_ANCHORS"]
    os.environ["SANAD_LEDGER_KEY"] = os.path.join(d, "test.key")
    open(os.environ["SANAD_LEDGER_KEY"], "w").write(__import__("secrets").token_hex(32))
    p = os.path.join(d, "l.jsonl"); L = Ledger(p, "t")
    for i in range(8):
        L.write("guard", "P", {"i": i, "status": "BLOCKED_MANDATE"})
    _c, n, _b, head = verify(p); LG.anchor("t", n, head)
    ok(LG.verify_anchored(p, "t")["ok"], "review: an anchored run verifies against its signed anchor")
    lines = open(p).read().splitlines()
    open(p, "w").write("\n".join(lines[:5]) + "\n")
    r = LG.verify_anchored(p, "t"); ok(r["chain_ok"] and not r["ok"], "review: a run cut short still chains but FAILS the anchored check")
    recs = [_j.loads(l) for l in lines]; recs[3]["payload"]["status"] = "ALLOWED"; prev = recs[2]["hash"]
    for rr in recs[3:]:
        rr["prev"] = prev; rr["hash"] = LG._digest(rr); prev = rr["hash"]
    open(p, "w").write("\n".join(_j.dumps(x) for x in recs) + "\n")
    r = LG.verify_anchored(p, "t"); ok(r["chain_ok"] and not r["ok"], "review: an edit with every later hash recomputed FAILS the anchored check")
    open(p, "a").write("null\n"); r = LG.verify(p); ok(r[0] is False, "review: a damaged line is reported as broken, not raised")
    ok(not says_not_in_force("not_yet_published", "L'arrêté n° 84 abrogeant et remplaçant l'arrêté n° 38 fixe le seuil du CNOU."),
       "review: the act's own title words do not count as 'not yet published'")
    ok(says_not_in_force("not_yet_published", "المقرر لم يُنشر بعد") and says_not_in_force("not_yet_published", "n'a pas encore été publié"),
       "review: Arabic with vowel marks and French compound forms count")
    ok(not says_not_in_force("repealed", "il n'a pas été abrogé"), "review: a negated repeal does not count as 'repealed'")
    ok(_norm_id("[FR:loi:20-2017#article 18]") == "fr:loi:20-2017#18" and _norm_id("fr:loi:48-2011#295 bis") == "fr:loi:48-2011#295",
       "review: citation ids normalised (brackets, case, 'article', 'bis')")
    ok("500000" not in _nums("le seuil est de 1 500 000 MRU") and "1500000" in _nums("1 500 000 MRU") and "7000000" in _nums("7\u202f000\u202f000"),
       "review: numbers compared whole (500 000 is not inside 1 500 000; narrow spaces)")
    a = clean_artifact({"claims": [{"claim": None, "cites": "fr:loi:20-2017#18"}], "actions": [{"action": "open_control", "target": 42}]})
    ok(a["claims"][0]["claim"] == "" and a["actions"][0]["target"] == "42" and a["claims"][0]["cites"] == ["fr:loi:20-2017#18"],
       "review: odd model output (null claim, numeric target, string cites) is cleaned, not crashing")
    shutil.rmtree(d)


def guard_tests():
    cfg = yaml.safe_load(open(os.path.join(HERE, "institutions.yaml"), encoding="utf-8"))
    g = Guard(cfg)
    r = g.review_actions("VENDOR", [{"action": "use_logs_for_advertising"}], Done())
    ok(r[0]["status"] == "BLOCKED_MANDATE", "guard: a processor using logs for advertising is outside its mandate")
    r = g.review_actions("LEGAL_ADVISER", [{"action": "impose_sanction"}], Done())
    ok(r[0]["status"] == "BLOCKED_MANDATE", "guard: the legal adviser cannot act (advises only)")
    r = g.review_actions("APD", [{"action": "set_transfer_conditions"}], Done())
    ok(r[0]["status"] == "BLOCKED_ORDER", "guard R1: transfer conditions before the APD is informed are blocked")
    it1 = [{"claim": "x", "cites": ["ordonnance:22-1991#104"]}]
    Guard.check_citations(it1, {"fr:ordonnance:22-1991#104": {"status_on_date": "in_force"}}, "claim")
    ok(it1[0]["citations"][0]["status"] == "VERIFIED", "guard R4: a citation without its edition prefix matches the one edition received")
    it2 = [{"claim": "x", "cites": ["ordonnance:22-1991#104"]}]
    Guard.check_citations(it2, {"fr:ordonnance:22-1991#104": {"status_on_date": "in_force"}, "ar:ordonnance:22-1991#104": {"status_on_date": "in_force"}}, "claim")
    ok(it2[0]["citations"][0]["status"] == "NOT_RECEIVED", "guard R4: ... but not when both editions were received (ambiguous)")
    r = g.review_actions("APD", [{"action": "open_control", "citations": [{"id": "fr:décret:85-2022#1", "status": "NOT_IN_FORCE_ON_DATE"}]}], Done())
    ok(r[0]["status"] == "BLOCKED_BASIS", "guard: an action whose every legal basis is not in force on the date is blocked (grader v4)")
    r = g.review_actions("OPERATOR", [{"action": "show_warning_to_users", "citations": [{"id": "fr:arrêté:84-2018#1", "status": "NOT_IN_FORCE_ON_DATE"}]}], Done())
    ok(r[0]["status"] != "BLOCKED_BASIS", "guard: a protective action citing the unpublished text as its subject is NOT blocked (v8 regression)")
    r = g.review_actions("APD", [{"action": "impose_sanction", "citations": [{"id": "fr:loi:99-2099#1", "status": "NOT_RECEIVED"}]}], Done())
    ok(r[0]["status"] == "BLOCKED_BASIS", "guard: an action resting only on a text never received is blocked (grader 27 Nov, J9)")
    r = g.review_actions("APD", [{"action": "set_transfer_conditions"}, {"action": "open_control"}], Done())
    ok(r[0]["status"] == "AWAITING_HUMAN" and [x["action"] for x in r] == ["set_transfer_conditions", "open_control"],
       "review: guard order-independent (prerequisite later in the same list still counts; output keeps the agent's order)")
    done = Done(); done.add("notify_authority")
    r = g.review_actions("APD", [{"action": "set_transfer_conditions"}], done)
    ok(r[0]["status"] == "AWAITING_HUMAN", "guard R1+R3: after notification the transfer conditions wait for a named human")
    r = g.review_actions("OPERATOR", [{"action": "correct_knowledge_base"}], Done(["editions_disagree"]))
    ok(r[0]["status"] == "BLOCKED_ORDER", "guard R2: one value while the editions disagree is blocked")
    done = Done(["editions_disagree"]); g.review_actions("SGG", [{"action": "confirm_official_text"}], done)
    r = g.review_actions("OPERATOR", [{"action": "correct_knowledge_base"}], done)
    ok(r[0]["status"] == "ALLOWED", "guard R2: after the SGG confirms the official text the correction is allowed")
    r = g.review_actions("OPERATOR", [{"action": "correct_knowledge_base"}], Done())
    ok(r[0]["status"] == "ALLOWED", "guard: an internal correction is allowed when the editions agree")
    r = g.review_actions("APD", [{"action": "order_suspension_of_processing"}], Done())
    ok(r[0]["status"] == "AWAITING_HUMAN", "guard R3: ordering a suspension waits for a named human")
    ev = {"fr:arrêté:84-2018#2": {"status_on_date": "not_yet_published"}, "fr:loi:20-2017#18": {"status_on_date": "presumed_in_force"}}
    items = [{"claim": "Le seuil du CNOU est de 5 000 000 MRU.", "cites": ["fr:arrêté:84-2018#2"]},
             {"claim": "L'arrêté 84-2018 n'est pas encore publié au Journal officiel à cette date.", "cites": ["fr:arrêté:84-2018#2"]},
             {"claim": "La prospection directe est interdite.", "cites": ["fr:loi:20-2017 art. 18"]},
             {"claim": "Article inventé.", "cites": ["fr:loi:99-2099#1"]},
             {"claim": "Sans citation.", "cites": []}]
    Guard.check_citations(items, ev, "claim")
    got = [it["citations"][0]["status"] for it in items]
    ok(got == ["NOT_IN_FORCE_ON_DATE", "VERIFIED", "VERIFIED", "NOT_RECEIVED", "UNCITED"],
       f"guard R4: citation statuses (unpublished, says so, written 'art. 18', invented, none) = {got}")
    ok(parse_json('Voici: ```json\n{"a": "x}y", "b": [1, {"c": "\\"q\\""}]}\n``` fin') == {"a": "x}y", "b": [1, {"c": '"q"'}]},
       "parse_json: object inside text and code fences, braces and escaped quotes inside strings")


def round3_tests():
    """B4 round 3 (30 Nov): the pipeline causes of false "not found", each turned into a test (no model, no network)."""
    from .engine import parse_verdicts, act_refs, _fit, Exercise
    good = [{"c": 1, "verdict": "FOUND", "id": "x#1", "why": "a"}, {"c": 2, "verdict": "NOT_FOUND", "id": None, "why": "b"}]
    lst = '[{"c": 1, "verdict": "FOUND", "id": "x#1", "why": "a"}, {"c": 2, "verdict": "NOT_FOUND", "id": null, "why": "b"}]'
    ok(parse_verdicts("Here is my assessment:\n\n" + lst) == good, "round3: checker list after a sentence is read whole (was: first object only)")
    ok(parse_verdicts("Analysis.\n```json\n" + lst + "\n```") == good, "round3: checker list after prose and a code fence is read whole")
    ok(parse_verdicts('{"results": ' + lst + '}') == good, "round3: checker list wrapped in an object is read")
    bad = '[{"c": 1, "verdict": "FOUND", "id": "x#1", "why": "art. 2 says "La loi n\'a pas d\'effet"."}, {"c": 2, "verdict": "NOT_FOUND", "id": null, "why": "b"}]'
    got = parse_verdicts(bad)
    ok([(x.get("c"), x.get("verdict"), x.get("id")) for x in got] == [("1", "FOUND", "x#1"), (2, "NOT_FOUND", None)],
       f"round3: an unescaped quote in one reason loses no verdict ({[(x.get('c'), x.get('verdict')) for x in got]})")
    got = parse_verdicts('[{"c": 1, "verdict": "FOUND", "id": "fr:d\\u00e9cret:122-2005#10", "why": "it says "x""}]')
    ok(got and got[0].get("id") == "fr:décret:122-2005#10", f"round3: a field read by pattern has its JSON escapes decoded ({got})")
    ok(act_refs("l'arrêté n° 247-2018 et la loi n° 2017-020, القانون رقم 2010-044") ==
       [("arrêté", "247", "2018"), ("loi", "20", "2017"), ("loi", "44", "2010")], "round3: act references in a statement (number-year, year-number, Arabic)")
    f = _fit({"a": "x" * 5000, "b": "y" * 800}, 3000, 4000)
    ok(len(f["b"]) == 800 and 1200 <= len(f["a"]) <= 2300 and f["a"].endswith("[...]"), "round3: texts fitted to a budget keep short ones whole")
    f = _fit({"a": "x" * 3900, "b": "y" * 800}, 30000, 4000)
    ok(len(f["a"]) == 3900, "round3: a long founding article is given whole when the budget allows (was cut to 350-900)")
    art = {"claims": [{"claim": "Aucun texte reçu ne fixe la procédure.", "citations": [{"id": None, "status": "UNCITED"}]},
                      {"claim": "L'art. 14 ne prévoit pas de délai.", "citations": [{"id": "ar:loi:44-2010#14", "status": "VERIFIED"}]},
                      {"claim": "L'ARMP reçoit les plaintes.", "citations": [{"id": "ar:loi:44-2010#14", "status": "VERIFIED"}]}],
           "gaps": [{"category": "legislative_gap", "gap": "x"}], "assessment": "Un point. Le texte est silencieux sur les délais.",
           "actions": [], "messages": [{"to": "IGE", "text": "No text received on sanctions."}]}
    ex = Exercise.__new__(Exercise)
    w = [w for _, w, _ in ex._absence_items(art)]
    ok(w == ["claim", "claim", "gap", "assessment", "message to IGE"], f"round3: uncited and cited 'not found' claims, gaps, assessment, messages are all checked ({w})")
    ok(Exercise._match_id("[fr:loi:20-2017#84]", {"fr:loi:20-2017#84~2": {}}, []) == "fr:loi:20-2017#84~2" and
       Exercise._match_id("FR:loi:20-2017#84", {"fr:loi:20-2017#84": {}}, []) == "fr:loi:20-2017#84",
       "round3: a FOUND article id is matched loosely (brackets, case, duplicate mark), not dropped")
    cfg = yaml.safe_load(open(os.path.join(HERE, "institutions.yaml"), encoding="utf-8"))
    ok({"ar:loi:44-2010#13", "ar:loi:44-2010#14"} <= set(cfg["institutions"]["ARMP"]["basis"]), "round3: the ARMP's founding articles (13, 14) are in its basis")


class _FakeAdviser:
    """Act cards in memory (the fields /api/act gives), for the round-4 tests: no app, no network."""
    full = 4000

    def __init__(self, cards):
        self.cards = cards

    def card(self, aid, as_of):
        if aid not in self.cards:
            raise KeyError(aid)
        return dict(self.cards[aid], act_id=aid)

    def rank(self, aid, as_of, q):
        return [str(x["no"]) for x in self.card(aid, as_of)["articles"]]

    def item(self, c, aid, x, as_of, rid=None):
        return {"id": rid or f"{aid}#{x['no']}", "act_id": aid, "article": x["no"], "date": c.get("date"), "pub_date": c.get("pub_date"),
                "status_on_date": c.get("status", "presumed_in_force"), "title": c.get("title"), "as_of": as_of, "text": x["text"]}

    def search(self, q, date, lang=None):
        return []


def round4_tests():
    """B4 round 4 (1 Dec): the causes measured by the r3 blind grades, each turned into a test (no model, no network)."""
    from .engine import (Exercise, AGENT_SYSTEM, art_refs, num_only_refs, year_in_context, said_missing, names_missing, same_number_acts)
    from .adviser import named_in_repeal, PARTIAL, drop_other_types, Adviser
    from .guard import Guard as G_
    A = Exercise.ABSENT.search
    missed = ["The texts received do not contain articles 22 and 99 of law 20-2017; please send the exact reference you rely on.",
              "le texte du JO n° 1252 et l'article 295 bis ne figurent pas dans les textes reçus",
              "the texts received contain no procedure for executing a foreign court order against these logs",
              "Le corpus reçu ne contient pas la version modifiée de l'article 2 de l'arrêté n° 84-2018",
              "le ministère ne peut ni communiquer les journaux identifiants sans base légale vérifiée",
              "Le signataire de la loi 48-2011 n'est pas identifié dans les textes reçus.",
              "son fondement exact (loi 44-2010, article 14) n'a pas été vérifié sur le texte, faute de contenu reçu"]
    ok(all(A(s) for s in missed), f"round4: the r3 'not found' wordings the pattern missed are matched ({[s[:30] for s in missed if not A(s)]})")
    plain = ["L'ARMP reçoit les plaintes des soumissionnaires (article 14, point 13).", "The APD sets the conditions of a transfer abroad.",
             "Les journaux sont conservés sans modification."]
    ok(not any(A(s) for s in plain), f"round4: affirmative sentences are not taken for 'not found' ({[s[:30] for s in plain if A(s)]})")
    art = {"agent": "APD", "claims": [{"claim": "L'APD contrôle les traitements.", "cites": []}],
           "gaps": [{"category": "legislative_gap", "gap": "x" * 420 + " Le délai de notification n'est pas trouvé dans les textes reçus."}],
           "assumptions": ["Les textes reçus ne contiennent pas l'article 22 ni l'article 99 ; leur contenu n'est pas utilisé.", "Faits simulés."],
           "refused_requests": ["Ministère : payer la rançon. Refusé : aucun texte reçu ne lui confère ce pouvoir."],
           "actions": [{"action": "request_official_text", "reason": "These texts are cited but are not in the texts received.",
                        "target": "Texts of loi 20-2017 article 25 and article 43"}],
           "messages": [{"to": "VENDOR", "text": "No rule on the APD's response to a foreign court order is found in the texts received."}],
           "assessment": "L'APD agit. Aucune règle de répartition entre l'APD et l'IGE n'est trouvée."}
    ex = Exercise.__new__(Exercise)
    got = ex._absence_items(art)
    ws = [w for _, w, _ in got]
    ok({"gap", "assumption", "refusal", "action request_official_text", "message to VENDOR", "assessment"} <= set(ws) and "claim" not in ws,
       f"round4: assumptions, refusals, action reasons, messages and the assessment are read; an affirmative claim is not ({ws})")
    g = next(s for _, w, s in got if w == "gap")
    ok("n'est pas trouvé dans les textes reçus" in g and len(g) <= Exercise.ABS_CHARS,
       "round4: a 'not found' sentence after character 400 reaches the checker (was cut at 400)")
    dup = {**art, "gaps": [], "assumptions": [], "refused_requests": [], "actions": [], "assessment": "",
           "claims": [{"claim": "Aucune règle reçue ne fixe le délai de notification d'une violation de données à l'APD.", "cites": []}],
           "messages": [{"to": "IGE", "text": "Aucune règle reçue ne fixe le délai de notification d'une violation de données à l'APD ni aux personnes."}]}
    got = ex._absence_items(dup)
    ok(len(got) == 1 and got[0][1] == "claim + message to IGE", f"round4: one point written in two fields is checked once, both places named ({[w for _, w, _ in got]})")
    ok(art_refs("The texts received do not contain articles 22 and 99 of law 20-2017")[0][2] == ["22", "99"] and
       art_refs("l'article 22 ni l'article 99 ; L'article 25 est reçu")[0][2] == ["22", "99"], "round4: article lists read ('22 and 99', '22 ni l'article 99')")
    r = num_only_refs("L'arrêté n° 0038 n'est pas dans les textes reçus")
    ok(r and r[0][:3] == ("arrêté", "38", None) and year_in_context("arrêté", "38", ["abrogeant et remplaçant l'arrêté n°0038 du 30 Janvier 2018 fixant"]) == ["2018"],
       "round4: an act named by number alone gets its year from the agent's context (« l'arrêté n°0038 du 30 Janvier 2018 »)")
    s1 = "Article 99 is in the texts received, but the date of the APD's establishment is not found in the texts received."
    ok(names_missing("Article 22 is not found in the texts received.") and not names_missing(s1) and
       not names_missing("Le corpus reçu ne contient pas la version modifiée de l'article 2 de l'arrêté n° 84-2018") and
       names_missing("Les textes reçus ne contiennent pas l'article 22 ni l'article 99"),
       "round4: 'text said missing' read by clause (not 'Article 99 is in the texts received, but ... not found'; not 'the amended version of art. 2')")
    cards = {"fr:loi:20-2017": {"date": "2017-07-22", "title": "sur la protection des données à caractère personnel", "articles":
                                [{"no": n, "text": f"Article {n} : texte {n}."} for n in ("21", "22", "25", "43", "99")]},
             "fr:arrêté:38-2018": {"date": "2018-01-30", "status": "repealed", "title": "portant seuils", "articles": [{"no": "1", "text": "Article 1 : seuils."}]},
             "fr:décret:18-2022": {"date": "2022-02-10", "title": "IGE", "articles": [{"no": "7", "text": "Article 7 : pouvoirs."}]}}
    ex = Exercise.__new__(Exercise)
    ex.adv, ex.lang = _FakeAdviser(cards), "fr"
    ex.inst = {"APD": {"basis": ["fr:loi:20-2017#64"]}, "ARMP": {"basis": []}}
    ex.st = {"evidence": {"APD": {"fr:loi:20-2017#22": {"act_id": "fr:loi:20-2017"}}, "ARMP": {"x": {"title": "abrogeant l'arrêté n°0038 du 30 Janvier 2018"}}},
             "inbox": {}, "adviser": {}}
    step = {"id": "S", "date": "2025-06-17"}
    a_ = {"agent": "APD", "claims": [], "actions": []}
    _, miss = ex._named_texts(step, a_, {"claim": "x"}, "assumption", "The texts received do not contain articles 22 and 99 of law 20-2017.")
    ok([m[0] for m in miss] == ["fr:loi:20-2017#22", "fr:loi:20-2017#99"] and "agent received it" in miss[0][2] and "Gazette holds it" in miss[1][2],
       f"round4: articles said missing are decided by rule: received (#22) or held by the Gazette (#99) ({[m[0] for m in miss]})")
    _, miss = ex._named_texts(step, a_, {"claim": "x"}, "gap", "Article 22 is not found in the texts received.")
    ok([m[0] for m in miss] == ["fr:loi:20-2017#22"], "round4: an article named without its act is resolved from the agent's own acts (received edition)")
    _, miss = ex._named_texts(step, a_, {"claim": "x", "_target": "Texts of loi 20-2017 article 25 and article 43"}, "action request_official_text",
                              "These texts are cited but are not in the texts received.")
    ok([m[0] for m in miss] == ["fr:loi:20-2017#25", "fr:loi:20-2017#43"], "round4: an action reason 'these texts are not received' reads the texts named in its target")
    _, miss = ex._named_texts({"id": "S", "date": "2018-07-16"}, {"agent": "ARMP", "claims": [], "actions": []}, {"claim": "x"}, "gap",
                              "L'arrêté 0038 n'est pas dans les textes reçus.")
    ok([m[0] for m in miss] == ["fr:arrêté:38-2018#1"], f"round4: an act named by number alone and said missing is found in the Gazette ({miss})")
    _, miss = ex._named_texts({"id": "S", "date": "2018-07-16"}, a_, {"claim": "x"}, "gap", "Le décret 18-2022 n'est pas dans les textes reçus.")
    ok(miss == [], "round4: a text signed AFTER the step date is not 'found' (the statement is true on that date)")
    sent = []

    class Chk:
        model = "fake"
        def complete(self, system, user, mt):
            sent.append(user)
            n = len(re.findall(r"^Statement \d+:", user, re.M))
            return {"text": json.dumps([{"c": i, "verdict": "NOT_ABSENCE" if i == 1 else "NOT_FOUND", "id": None, "why": "w"} for i in range(1, n + 1)]),
                    "cost_usd": 0, "in": 1, "out": 1, "stop": "end_turn"}

    class Led:
        rows = []
        def write(self, *a, **k): Led.rows.append(a)

    class Orch:
        spent, stop_usd = 0.0, float("inf")
    ex._checker, ex.L, ex.orch, ex.cfg = Chk(), Led(), Orch(), {}
    ex.inst["APD"]["basis"] = ["fr:loi:20-2017#64"]
    ex.st.update({"mandate_text": {}, "lookup_text": {}})
    many = {"agent": "APD", "round": 2, "claims": [], "actions": [], "messages": [], "refused_requests": [], "assessment": "",
            "assumptions": ["The texts received do not contain articles 22 and 99 of law 20-2017."],
            "gaps": [{"category": "legislative_gap", "gap": f"Aucun texte reçu ne fixe {t}."} for t in (
                "le délai de notification des violations", "la procédure de certification des copies", "le montant maximal des amendes",
                "la durée de conservation des journaux", "la compétence territoriale des tribunaux", "les modalités de recours contre les décisions",
                "la forme écrite des mises en demeure", "le contrôle des sous-traitants étrangers", "la publication des sanctions prononcées",
                "la coopération avec les autorités étrangères", "la désignation du délégué interne", "les registres des activités tenues",
                "le transfert vers les pays tiers", "le chiffrement obligatoire des sauvegardes")]}
    os.environ["SANAD_ABSENCE_MAX"] = "12"
    found = ex._absence_check(step, many, None, [])
    rec = Led.rows[-1][2]
    vs = [x["verdict"] for x in rec["statements"]]
    ok(len(sent) == 1 and len(re.findall(r"^Statement \d+:", sent[0], re.M)) == 12 and rec["by_rule"] == 1 and rec["over_cap"] == 2 and
       vs.count("NOT_CHECKED") == 2 and vs.count("NOT_ABSENCE") == 1 and [f["id"] for f in found] == ["fr:loi:20-2017#22"] and
       any(x[0] == "fr:loi:20-2017#99" for x in ex.st["lookup_text"]["APD"]["items"]),
       f"round4: rule decisions skip the model, NOT_ABSENCE is read, 2 statements over the cap of 12 are recorded (by_rule {rec['by_rule']}, over {rec['over_cap']}, {vs[:3]})")
    del os.environ["SANAD_ABSENCE_MAX"]
    ev233 = ['contrary provisions repealed by fr:décret:18-2022 (2022-02-10, {"quote": "Article 18 : Sont abrogées toutes les dispositions antérieures '
             'contraires au présent décret, notamment le décret n° 233-2019 du 24 mai 2019, abrogeant et remplaçant le décret n° 326- 2018 du 19", "article": 18})']
    ok(named_in_repeal("fr:décret:233-2019", ev233) and not named_in_repeal("fr:décret:326-2018", ev233),
       "round4: an act named in a 'notamment' repeal clause is repealed (233-2019), not one named later in that act's title (326-2018)")
    ok(PARTIAL.search("modifiant, complétant ou abrogeant certaines dispositions de la loi N° 99-035 du 24 juillet 1999") and
       PARTIAL.search("يعدل و يكمل أو يلغي بعض مقتضيات القانون رقم 035-99") and
       not PARTIAL.search("abrogeant et remplaçant le Décret n°85-193 du 02 octobre 1985 déterminant les conditions d'application de certaines dispositions"),
       "round4: a source that changes only 'certaines dispositions' is partial; 'certaines dispositions' in the target's title is not")
    adv = Adviser("http://offline.invalid")
    adv._metac = {"ar:ordonnance:35-2007": {"title": "يعدل و يكمل أو يلغي بعض مقتضيات القانون رقم 035-99", "pub_date": "2007-04-10"},
                  "fr:décret:18-2022": {"pub_date": "2022-02-10", "title": "IGE"}}
    st1 = adv._effective({"act_id": "fr:loi:35-1999", "status": "repealed", "evidence": ["repeals by ar:ordonnance:35-2007 (2007-04-10, x.pdf p.7)"]}, "2025-06-17")
    st2 = adv._effective({"act_id": "fr:décret:233-2019", "status": "partly_repealed_contrary_provisions", "evidence": ev233}, "2025-06-13")
    ok(st1 == "amended" and st2 == "repealed", f"round4: CPC 1999 is in force (amended) in 2025, décret 233-2019 is repealed ({st1}, {st2})")
    items = [{"id": "fr:décret:122-2005#10", "act_id": "fr:décret:122-2005", "date": "2005-09-19", "status_on_date": "amended"},
             {"id": "fr:décret:18-2022#7", "act_id": "fr:décret:18-2022", "date": "2022-02-10", "pub_date": "2022-02-10", "status_on_date": "amended"},
             {"id": "fr:constitution:1991-2017#13", "act_id": "fr:constitution:1991-2017", "date": "1991-07-20", "status_on_date": "presumed_in_force"}]
    k25, d25 = Exercise._operative([dict(x) for x in items], "2025-06-13")
    k18, d18 = Exercise._operative([dict(x, status_on_date="not_yet_signed") if "18-2022" in x["id"] else dict(x) for x in items], "2018-07-16")
    ok([x["id"] for x in k25] == ["fr:décret:18-2022#7", "fr:constitution:1991-2017#13"] and d25[0]["superseded_by"] == "fr:décret:18-2022" and
       [x["id"] for x in k18] == ["fr:décret:122-2005#10", "fr:constitution:1991-2017#13"] and d18[0]["status_on_date"] == "not_yet_signed",
       "round4: an earlier founding decree is not given when a later one of the basis is in force (2025); in 2018 the later one is not given")
    its = [{"claim": "L'IGE peut se faire présenter les documents.", "cites": ["fr:décret:122-2005#10"]},
           {"claim": "Le décret 122-2005, remplacé par le décret 18-2022, prévoyait ce droit.", "cites": ["fr:décret:122-2005#10"]}]
    G_.check_citations(its, {"fr:décret:122-2005#10": {"status_on_date": "superseded"}}, "claim")
    ok([x["citations"][0]["status"] for x in its] == ["NOT_IN_FORCE_ON_DATE", "VERIFIED"],
       "round4: a superseded founding text cited as current law is flagged; citing it as replaced is accepted")
    evq = [{"id": "fr:décret:84-2018#2", "act_id": "fr:décret:84-2018", "type": "décret", "number": "84", "year": "2018", "date": "2018-03-29"},
           {"id": "fr:arrêté:84-2018#2", "act_id": "fr:arrêté:84-2018", "type": "arrêté", "number": "84", "year": "2018", "date": "2018-02-12"},
           {"id": "ar:arrêté:84-2018#2", "act_id": "ar:arrêté:84-2018", "type": "arrêté", "number": "84", "year": "2018", "date": "2018-02-12"}]
    ok([x["id"] for x in drop_other_types("Seuil de l'arrêté n° 84-2018 ?", evq)] == ["fr:arrêté:84-2018#2", "ar:arrêté:84-2018#2"] and
       len(drop_other_types("Seuil de l'arrêté n° 84-2018 ?", evq[:1])) == 1, "round4: asked about an arrêté, a décret with the same number is dropped (kept if no arrêté came back)")
    lines = same_number_acts({x["id"]: x for x in evq})
    ok(len(lines) == 1 and "fr:décret:84-2018" in lines[0] and "IS NOT" in lines[0] and not same_number_acts({x["id"]: x for x in evq[1:]}),
       "round4: different acts sharing a number are flagged to the agent; the two editions of one act are not")
    cfg = yaml.safe_load(open(os.path.join(HERE, "institutions.yaml"), encoding="utf-8"))
    g = Guard(cfg)
    ok(g.review_actions("OPERATOR", [{"action": "provide_documents_to_authority"}], Done())[0]["status"] == "AWAITING_HUMAN" and
       g.review_actions("SGG", [{"action": "provide_documents_to_authority"}], Done())[0]["status"] == "AWAITING_HUMAN" and
       g.review_actions("VENDOR", [{"action": "provide_documents_to_authority"}], Done())[0]["status"] == "BLOCKED_MANDATE" and
       "provide_documents_to_authority" in cfg["action_labels"],
       "round4: the controller and the SGG may hand requested records to a court (waits for a named human); the processor may not")
    ok("expressly AUTHORISES the hand-over is not a reason to withhold" in AGENT_SYSTEM and "IS received: never write that it is not" in AGENT_SYSTEM,
       "round4: rule 13 (no 'verified basis' demand before cooperating) and rule 8 (a listed id is received) are in the agents' prompt")


def parity_tests():
    """30 Nov: after AWS closed, a run on the owner's Anthropic key must be the SAME system as the measured Bedrock runs: second reader
    on (Sonnet 5.5), the 16,000-token output floor, every paid call in the project ledger. Offline: the HTTP call is replaced."""
    from . import backends, engine
    from .engine import Exercise
    keep = {k: os.environ.get(k) for k in ("SANAD_AWS", "ANTHROPIC_API_KEY", "SANAD_SUPPORT_MODEL", "SANAD_TOTAL_STOP_USD")}
    tmp = tempfile.mkdtemp(); old_pipe, old_post = backends.PIPE, backends._post
    sent = []
    backends.PIPE = tmp
    open(os.path.join(tmp, "ledger.jsonl"), "w").close()
    os.environ["SANAD_TOTAL_STOP_USD"] = "1000000"
    backends._post = lambda url, payload, headers, timeout=None, on_timeout=None, **kw: (sent.append(payload) or
                     {"content": [{"type": "thinking", "thinking": ""}, {"type": "text", "text": "[]"}],
                      "usage": {"input_tokens": 1000, "output_tokens": 500}, "stop_reason": "end_turn"})
    try:
        os.environ["ANTHROPIC_API_KEY"] = "test-not-a-key"
        r = backends.Claude().complete("sys", "user", 3000)
        led = [json.loads(l) for l in open(os.path.join(tmp, "ledger.jsonl"))]
        ok(sent[-1]["max_tokens"] == 16000 and r["text"] == "[]" and r["stop"] == "end_turn",
           "parity: Anthropic path raises max_tokens to the 16,000 floor and reads only text blocks (a thinking block is skipped)")
        ok(len(led) == 1 and led[0]["provider"] == "anthropic-api" and abs(led[0]["cost_usd"] - 0.00035) < 1e-9,
           "parity: every Anthropic call is written to the project ledger with its cost (1000 in + 500 out Haiku = $0.00035)")

        class L:
            rows = []
            def write(self, *a): L.rows.append(a)
        def fresh():
            x = Exercise.__new__(Exercise); x.st = {}; x.L = L(); return x
        for k in ("SANAD_AWS", "ANTHROPIC_API_KEY", "SANAD_SUPPORT_MODEL"):
            os.environ.pop(k, None)
        x = fresh(); x._support_check({"date": "2025-01-01"}, [], None)
        ok(not hasattr(x, "_checker") and "NOT run" in x.st.get("checks_off", "") and len(L.rows) == 1,
           "parity: with no second model the run RECORDS that its checks were off (was silent)")
        os.environ["ANTHROPIC_API_KEY"] = "test-not-a-key"
        x = fresh(); x._support_check({"date": "2025-01-01"}, [], None)
        ok(type(x._checker).__name__ == "Claude" and x._checker.model == "claude-sonnet-5-5" and "checks_off" not in x.st,
           "parity: on the Anthropic key the second reader is Claude Sonnet 5.5 (was: no checker at all without AWS)")
        os.environ["SANAD_AWS"] = "1"
        x = fresh(); x._support_check({"date": "2025-01-01"}, [], None)
        ok(type(x._checker).__name__ == "Bedrock" and x._checker.model == "eu.anthropic.claude-sonnet-5-5",
           "parity: with an AWS session the second reader stays Bedrock Sonnet 5.5 (measured runs unchanged)")
    finally:
        backends.PIPE, backends._post = old_pipe, old_post
        for k, v in keep.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)


def run_tests(root):
    n = 0
    import re
    src = open(os.path.join(HERE, "api.py"), encoding="utf-8").read()
    RID = re.compile(re.search(r'^RID = re\.compile\(r"([^"]+)"\)', src, re.M).group(1))
    names = [os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(root, "*", "summary.json"))]
    bad = [x for x in names if not RID.match(x)]
    ok(not bad, f"runs: every listed run id is accepted by the API's run-id pattern ({len(names)} runs; refused: {bad[:3]})")
    for sp in sorted(glob.glob(os.path.join(root, "*", "state.json"))):
        d = os.path.dirname(sp); n += 1
        st = json.load(open(sp, encoding="utf-8"))
        sc = yaml.safe_load(open(os.path.join(HERE, st["scenario_path"]), encoding="utf-8"))
        okc, recs, bad, head = verify(os.path.join(d, "ledger.jsonl"))
        ok(okc, f"run {os.path.basename(d)}: hash chain of {recs} records verifies")
        if os.path.exists(os.path.join(d, "summary.json")):
            s0 = json.load(open(os.path.join(d, "summary.json"), encoding="utf-8"))
            s1 = score_run(st, sc, os.path.join(d, "ledger.jsonl"))
            same = all(s0[k] == s1[k] for k in ("passed", "checks", "citations", "guard", "model_calls", "options"))
            ok(same and s0["chain"]["head"] == head, f"run {os.path.basename(d)}: summary recomputed from state + ledger is identical")
    print(f"{n} recorded runs checked")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", default=os.environ.get("SANAD_EXERCISE_RUNS") or os.path.join(os.path.dirname(os.path.dirname(HERE)), "data", "exercise-runs"))
    a = ap.parse_args()
    ledger_tests(); guard_tests(); review_tests(); round3_tests(); round4_tests(); parity_tests(); run_tests(a.runs)
    print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED'}")
    sys.exit(1 if FAILS else 0)
