"""Detector 2 -- contradiction candidates (card-value conflicts).
Group AI-written card values (authority + deadline/penalty quantities) by a normalized subject key; emit CROSS-ACT pairs
that share a subject signature (>=2 subjects) but give a DIFFERENT value. Drop pairs where one act clearly repeals the
other (legal_graph.event) or either act is fully repealed (categories.act_status) so both could be in force on one date.
Grounding: RESEARCH-CONFLICTS 6.1-A ('compare card fields grouped by procedure, not text pairs; value/unit/article/in-force
interval; a candidate is a group where two in-force rules give different values') + checklist 2.4 (both in force, not an erratum).
Cards are UNCHECKED silver labels (27% Sonnet/Haiku disagreement) -> every candidate must be re-read by the judge.

Run:  ~/venvs/general/bin/python ca2_contradiction.py
"""
import json, re, collections, time
import ca_common as C

MAXGROUP = 400
MIN_SHARED = 2
AUTH_MIN_SHARED = 3
AUTH_MIN_JACC = 0.5
HEAD = re.compile(r"(?:Minist[eè]re|Secr[ée]tariat|Pr[ée]sidence|Premier Ministre|Soci[ée]t[ée]|Office|Agence|Caisse|Banque|"
                  r"Centre|Commission|Conseil|Autorit[ée]|[EÉ]tablissement|Institut|Fonds|Direction|Inspection|Commissariat|"
                  r"Haute Autorit[ée]|Cour|Tribunal|Wali|Hakem|Gouverneur|وزار|مديري|هيئ|مجلس)", re.I)


def inst_head(s):
    """first institution head phrase in an authority string, as an alphanumeric key (compares WHO, ignoring punctuation and a
    trailing Arabic gloss so 'ANAC)' and 'ANAC (المدير…)' are seen as the same body)."""
    m = HEAD.search(s or "")
    seg = (s or "")[m.start():m.start() + 70] if m else (s or "")[:60]
    return C.namekey(seg)
GENERIC = {"journal officiel", "sommaire", "divers", "actes divers", "nomination", "nominations", "avis",
           "communique", "decret", "arrete", "loi", "ordonnance", "decision", "republique islamique de mauritanie"}
FR_NUM = {"un": 1, "une": 1, "deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9,
          "dix": 10, "quinze": 15, "vingt": 20, "trente": 30, "quarante": 40, "soixante": 60, "cent": 100}
AR_DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def to_days(n, unit):
    u = unit.lower()
    if u.startswith(("jour", "يوم")): return n
    if u.startswith(("semaine", "أسب")): return n * 7
    if u.startswith(("mois", "شهر")): return n * 30
    if u.startswith(("an", "ann", "سن")): return n * 365
    if u.startswith(("heure", "ساع")): return n / 24.0
    return None


DUR = re.compile(r"(\d{1,4}|un|une|deux|trois|quatre|cinq|six|sept|huit|neuf|dix|quinze|vingt|trente|quarante|soixante|cent)\s*"
                 r"(jours?|mois|ans?|ann[ée]es?|semaines?|heures?)\b", re.I)
MONEY = re.compile(r"(\d[\d\s. ]{0,15}\d|\d)\s*(UM|MRO|MRU|ouguiyas?|francs?|FCFA|unit[ée]s? de compte|dollars?|euros?|dirhams?)\b", re.I)
PCT = re.compile(r"(\d{1,3}(?:[.,]\d{1,2})?)\s*(?:%|pour cent|p\.?\s*100)", re.I)


def quantities(text):
    """-> set of (qtype, canonical_value) found in a deadline/penalty snippet."""
    t = (text or "").translate(AR_DIG)
    out = set()
    for m in DUR.finditer(t):
        raw = m.group(1).lower()
        n = FR_NUM.get(raw, None)
        if n is None:
            try: n = int(raw)
            except: continue
        d = to_days(n, m.group(2))
        if d is not None:
            d = round(d, 2)
            out.add(("delay_days", str(int(d)) if float(d).is_integer() else str(d)))
    for m in MONEY.finditer(t):
        val = re.sub(r"[\s .]", "", m.group(1))
        unit = C.norm(m.group(2)).rstrip("s")
        unit = {"ouguiya": "UM", "um": "UM", "mro": "UM", "mru": "UM"}.get(unit, unit)
        if val.isdigit():
            out.add(("money_%s" % unit, val))
    for m in PCT.finditer(t):
        out.add(("percent", m.group(1).replace(",", ".")))
    return out


def card_quantities(card):
    out = set()
    for fld in ("deadlines", "penalties"):
        for it in card.get(fld, []) or []:
            if isinstance(it, dict):
                out |= quantities(it.get("text", ""))
    return out


def main():
    t0 = time.time()
    meta, twin = C.load_work_meta()
    status = C.load_act_status()
    repeal = C.load_repeal_pairs()

    RULE_KINDS = {"normative", "organisational", "organisationnel"}
    con = C.ro(C.CARDS)
    cards = {}
    for aid, j in con.execute("SELECT act_id, json FROM card WHERE json IS NOT NULL"):
        try:
            d = json.loads(j)
        except Exception:
            continue
        if d.get("kind") not in RULE_KINDS:
            continue
        subs = {C.norm(x) for x in d.get("subjects", []) if str(x).strip()}
        subs = {s for s in subs if s and s not in GENERIC and len(s) > 2}
        if len(subs) < MIN_SHARED:
            continue
        cards[aid] = {"subs": subs, "kind": d.get("kind"), "authority": d.get("authority") or "",
                      "qty": card_quantities(d), "applies_to": d.get("applies_to") or "",
                      "deadlines": d.get("deadlines", []), "penalties": d.get("penalties", [])}
    con.close()
    print("cards usable (>=2 specific subjects):", len(cards), flush=True)

    inv = collections.defaultdict(list)
    for aid, c in cards.items():
        for s in c["subs"]:
            inv[s].append(aid)
    usable = {s: lst for s, lst in inv.items() if 2 <= len(lst) <= MAXGROUP}
    print("grouping subjects used:", len(usable), "(skipped generic/oversize:", len(inv) - len(usable), ")", flush=True)

    shared = collections.Counter()
    for s, lst in usable.items():
        lst = sorted(set(lst))
        for i in range(len(lst)):
            for k in range(i + 1, len(lst)):
                shared[(lst[i], lst[k])] += 1
    print("raw co-occurring pairs:", len(shared), flush=True)

    outp = f"{C.OUT}/contradiction-candidates.jsonl"
    nw = 0
    chan = collections.Counter()
    with open(outp, "w") as f:
        for (a, b), sh in shared.items():
            if sh < MIN_SHARED:
                continue
            if C.is_twin(a, b, twin):
                continue
            if C.one_repeals_other(a, b, repeal):
                continue
            sa = (status.get(a) or (None,))[0]
            sb = (status.get(b) or (None,))[0]
            if sa == "repealed" or sb == "repealed":
                continue
            ca, cb = cards[a], cards[b]
            subj_jacc = len(ca["subs"] & cb["subs"]) / len(ca["subs"] | cb["subs"])
            diffs = []
            ha, hb = inst_head(ca["authority"]), inst_head(cb["authority"])
            if (ca["authority"] and cb["authority"] and sh >= AUTH_MIN_SHARED and subj_jacc >= AUTH_MIN_JACC
                    and ha and hb and ha != hb and ha not in hb and hb not in ha):
                diffs.append({"channel": "authority", "a_head": ha, "b_head": hb,
                              "a_value": ca["authority"][:200], "b_value": cb["authority"][:200]})
            ta = collections.defaultdict(set); tb = collections.defaultdict(set)
            for (qt, v) in ca["qty"]: ta[qt].add(v)
            for (qt, v) in cb["qty"]: tb[qt].add(v)
            for qt in set(ta) & set(tb):
                if (ta[qt] - tb[qt]) and (tb[qt] - ta[qt]):
                    diffs.append({"channel": "amount", "qtype": qt,
                                  "a_value": sorted(ta[qt]), "b_value": sorted(tb[qt])})
            if not diffs:
                continue
            for d in diffs:
                chan[d["channel"]] += 1
            shared_subs = sorted(ca["subs"] & cb["subs"])
            ma, mb = meta.get(a, {}), meta.get(b, {})
            rec = {
                "detector": "contradiction", "pair_id": f"{a}__{b}",
                "shared_subjects": shared_subs, "n_shared": sh, "subject_jaccard": round(subj_jacc, 3), "diffs": diffs,
                "a": {"act_id": a, "kind": ca["kind"], "type_class": ma.get("type_class"), "date": ma.get("date"),
                      "rank": C.rank_of(ma.get("type_class")), "status": sa, "applies_to": ca["applies_to"][:200],
                      "authority": ca["authority"][:200],
                      "deadlines": [it.get("text", "")[:200] for it in ca["deadlines"] if isinstance(it, dict)][:4],
                      "penalties": [it.get("text", "")[:200] for it in ca["penalties"] if isinstance(it, dict)][:4]},
                "b": {"act_id": b, "kind": cb["kind"], "type_class": mb.get("type_class"), "date": mb.get("date"),
                      "rank": C.rank_of(mb.get("type_class")), "status": sb, "applies_to": cb["applies_to"][:200],
                      "authority": cb["authority"][:200],
                      "deadlines": [it.get("text", "")[:200] for it in cb["deadlines"] if isinstance(it, dict)][:4],
                      "penalties": [it.get("text", "")[:200] for it in cb["penalties"] if isinstance(it, dict)][:4]},
                "judge_task": "Do these two acts set DIFFERENT values (authority or amount/deadline) for the SAME object, both in force on one date (checklist 2.4: same object/addressee/territory, not an FR/AR erratum)? Cards are unchecked -- confirm against the article text.",
            }
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            nw += 1
    print(f"WROTE {nw} -> {outp}  channels={dict(chan)}  in {round(time.time()-t0)}s", flush=True)


if __name__ == "__main__":
    main()
