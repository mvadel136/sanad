"""Detector 3 -- competence / authority conflict (most novel; least prior art -- RESEARCH-CROSS-ARTICLE sec.4).
Regex-mine power wording per article; extract (institution, power-phrase, scope) triples; normalize the institution name
(build_categories.namekey/norm + HEAD vocabulary); emit CROSS-ACT pairs where two DIFFERENT institutions hold a SIMILAR
power over a SIMILAR scope. Excludes the standard execution/publication clause ('est charge de l'execution du present ...').
Grounding: Ahn-style (institution, power, scope) extraction + Albania Law-Overlap design (several institutions claim the
same regulatory area); 'treat output as hypotheses for the jurist' (RESEARCH-CROSS-ARTICLE 'Methods we should adopt').

Run:  nice -n 15 ~/venvs/general/bin/python ca3_competence.py
"""
import re, collections, time
import ca_common as C

MIN_LEN = 120
SCOPE_JACC = 0.5
MIN_SHARED_SCOPE = 3
MAXDF = 400
MAXG = 600

POWER = re.compile(r"est charg[ée]s? de|est habilit[ée]s?|a comp[ée]tence pour|exerce les attributions|"
                   r"est comp[ée]tent[e]?s?|sont charg[ée]s? de|يختص|يتولى|"
                   r"يكلف|يناط ب")
HEAD = re.compile(r"(?:Minist[eè]re|Ministre|Secr[ée]taire d'[EÉ]tat|Secr[ée]tariat|Pr[ée]sidence|Soci[ée]t[ée]|Office|Agence|"
                  r"Caisse|Banque|Centre|Commission|Conseil|Autorit[ée]|[EÉ]tablissement|Institut|Fonds|Direction|Directeur|"
                  r"Inspection|Commissariat|Cour|Tribunal|Wali|Hakem|Gouverneur|Comit[ée]|Haut Commiss|Haut Conseil|Bureau|"
                  r"D[ée]l[ée]gation|R[ée]gie|Corps|Brigade|Garde)", re.I)
EXEC_NORM = re.compile(r"^(?:l'|d'|de l'|de la |a l'|a la )?(?:execution|application|mise en oeuvre|publication) "
                       r"(?:du |de la |de l'|des |au )?(?:present|presente|journal)|"
                       r"^تنفيذ (?:هذا|هذه)")
CUT = re.compile(r"\.\s|\n\s*\n|\s(?:JOURNAL OFFICIEL|D[EÉ]CRET|ARR[EÊ]T[EÉ]|D[EÉ]CISION|LOI\s+n|ORDONNANCE)\b|"
                 r"\s\d{1,2}\s+(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre)\s+\d{4}", re.I)

STOP = set("le la les de des du un une et a au aux en dans sur par pour ou qui que ce cette ces son sa ses leur leurs il "
           "elle ils elles est sont etre avec sans sous entre vers chez ainsi que dont donc lors selon apres avant lui "
           "the of and to in present presente toute tous toutes chaque meme autre autres sera seront "
           "execution application publie publication journal officiel republique islamique mauritanie decret arrete "
           "decision ordonnance portant procedure urgence suivant conformement".split())


def cut_scope(s):
    m = CUT.search(s)
    return (s[:m.start()] if m else s)[:180].strip(" \n\t:,.;'’-")


GENERIC_SCOPE = set("gestion administration coordination execution decisions conseil rend compte auquel services activites "
                    "ensemble fonctionnement suivi controle oeuvre mise elaboration direction supervision organisation "
                    "affaires objet titre operations relatives fin departement avis donner confiees traiter nom prises".split())
STD_CLAUSE = re.compile(
    r"decisions? (?:prises? par |du )(?:le )?conseil d.?administration|rend compte de sa gestion|"
    r"recettes et des depenses|depenses et des recettes|comptabilite publique|plan comptable|formes prescrites|"
    r"reforme[,]? etude (?:ou|et) mission|mission que (?:leur|lui) confie|"
    r"l.?interim (?:du|de la|de l)|centralisation du courrier|secretariat particulier|"
    r"traduction de tous les documents|affaires qui (?:lui|leur) sont confiees")


def is_std_clause(scope):
    return bool(STD_CLAUSE.search(C.norm(scope)))


def content_words(scope):
    out = set()
    for w in re.findall(r"[A-Za-zÀ-ɏ؀-ۿ]+", scope):
        wn = C.norm(w)
        if not wn or wn in STOP:
            continue
        if re.match(r"^[؀-ۿ]+$", w):
            if len(wn) >= 3:
                out.add(wn)
        elif len(wn) >= 4:
            out.add(wn)
    return out


def inst_key(phrase):
    return C.namekey(phrase)


def main():
    t0 = time.time()
    meta, twin = C.load_work_meta()
    status = C.load_act_status()
    repeal = C.load_repeal_pairs()

    con = C.ro(C.LG)
    triples = []
    scanned = 0
    for rowid, act_id, text in con.execute(f"SELECT rowid,act_id,text FROM article WHERE length(text)>={MIN_LEN}"):
        scanned += 1
        for m in POWER.finditer(text):
            p, e = m.start(), m.end()
            scope_raw = cut_scope(text[e:e + 220])
            if not scope_raw or EXEC_NORM.search(C.norm(scope_raw)):
                continue
            words = content_words(scope_raw)
            if len(words) < MIN_SHARED_SCOPE:
                continue
            before = text[max(0, p - 170):p]
            heads = list(HEAD.finditer(before))
            if not heads:
                continue
            inst_phrase = re.sub(r"\s+", " ", before[heads[-1].start():]).strip(" ,;:'’")
            k = inst_key(inst_phrase)
            if len(k) < 4:
                continue
            triples.append((rowid, act_id, k, inst_phrase[:120], text[p:e], scope_raw[:200], frozenset(words)))
    con.close()
    print(f"scanned {scanned} articles; substantive power triples: {len(triples)}", flush=True)

    df = collections.Counter()
    for tr in triples:
        for w in tr[6]:
            df[w] += 1
    inv = collections.defaultdict(list)
    for i, tr in enumerate(triples):
        for w in tr[6]:
            if df[w] <= MAXDF:
                inv[w].append(i)

    seen = set()
    cand = []
    for w, idxs in inv.items():
        if len(idxs) > MAXG:
            continue
        for a in range(len(idxs)):
            for b in range(a + 1, len(idxs)):
                i, j = idxs[a], idxs[b]
                key = (i, j) if i < j else (j, i)
                if key in seen:
                    continue
                seen.add(key)
                ti, tj = triples[i], triples[j]
                if ti[1] == tj[1] or C.is_twin(ti[1], tj[1], twin):
                    continue
                ki, kj = ti[2], tj[2]
                if ki == kj or ki in kj or kj in ki:
                    continue
                wi, wj = ti[6], tj[6]
                inter = len(wi & wj)
                if inter < MIN_SHARED_SCOPE:
                    continue
                jac = inter / len(wi | wj)
                if jac < SCOPE_JACC:
                    continue
                cand.append((i, j, jac, sorted(wi & wj)))
    print("competence candidate pairs:", len(cand), flush=True)

    outp = f"{C.OUT}/competence-candidates.jsonl"
    with open(outp, "w") as f:
        for i, j, jac, shared in cand:
            ti, tj = triples[i], triples[j]
            ai, aj = ti[1], tj[1]
            ma, mb = meta.get(ai, {}), meta.get(aj, {})
            rec = {
                "detector": "competence_conflict", "pair_id": f"{ti[0]}__{tj[0]}",
                "scope_overlap_jaccard": round(jac, 3), "shared_scope_words": shared,
                "a": {"rowid": ti[0], "act_id": ai, "institution": ti[3], "institution_key": ti[2],
                      "power": ti[4], "scope": ti[5], "type_class": ma.get("type_class"), "date": ma.get("date"),
                      "rank": C.rank_of(ma.get("type_class")), "status": (status.get(ai) or (None,))[0]},
                "b": {"rowid": tj[0], "act_id": aj, "institution": tj[3], "institution_key": tj[2],
                      "power": tj[4], "scope": tj[5], "type_class": mb.get("type_class"), "date": mb.get("date"),
                      "rank": C.rank_of(mb.get("type_class")), "status": (status.get(aj) or (None,))[0]},
                "flags": {"one_repeals_other": C.one_repeals_other(ai, aj, repeal),
                          "cross_lingual": ma.get("edition") != mb.get("edition"),
                          "scope_is_internal_mgmt": set(shared) <= GENERIC_SCOPE,
                          "standard_clause": is_std_clause(ti[5]) or is_std_clause(tj[5])},
                "judge_task": "Do TWO DIFFERENT institutions here claim the SAME power over the SAME scope (exclusive-competence conflict), or is it intended concurrent/complementary authority, delegation, or a successive reorganisation (same body renamed)? Hypothesis for a jurist.",
            }
            f.write(__import__("json").dumps(rec, ensure_ascii=False) + "\n")
    print(f"WROTE {len(cand)} -> {outp} in {round(time.time()-t0)}s", flush=True)


if __name__ == "__main__":
    main()
