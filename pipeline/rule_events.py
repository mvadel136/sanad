"""Repeal events read by a FIXED RULE from the articles themselves (27 Nov 2026, plan step D11). Free, no AI, idempotent.
Why: an article that "abroge toutes les dispositions antérieures contraires, notamment la loi n° 2007-048 …" repeals a NAMED act, and the
acting act is certain (the act that holds the article). 260 French articles say so; 198 of them were no event in either edition: the
AI-read change lists missed them, or attached the clause to the wrong act. Example: the 2007 slavery law. Its only event came from the
Arabic edition, attached to loi 2015-030 because the Arabic loi 2015-031 is not in the index ("acting act uncertain"); the French article
26 of loi 2015-031 gave no event, so the site said "repealed in part by loi 2015-030" next to answers citing loi 2015-031.
Rule (French articles): "abrog… [toutes] [les] dispositions [antérieures] contraires …(<= 40 chars)… notamment [celles de] [la|l'|le]
<loi|ordonnance|décret> [n°] <number and year in any of 2007-048, 48-2007, 83.213 (old: year first, 2 digits), 199-86>"; both-2-digit
numbers ("77-12") are skipped (ambiguous). The named act must exist in the index (same type, number, year).
Writes events kind repeals_contrary, method "rule-notamment" (article quoted in source), date = the acting act's date (else left to
fill_event_dates.py). A rule event with the same target as an "acting act uncertain" event of the SAME issue date replaces it: the uncertain
event's kind gets "_unverified" and its method " | superseded: rule event from <act> art. <n>".
Runs after event_check.py and before fill_event_dates.py. Usage: python3 rule_events.py [legal_graph.sqlite] [--dry]
"""
import collections, json, os, re, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
RX = re.compile(r"abrog\w*\s+(?:toutes\s+)?(?:les\s+)?dispositions\s+(?:ant[ée]rieures\s+)?contraires[^.;]{0,40}?notamment\s+(?:celles\s+de\s+)?"
                r"(?:la|l['’]|le)?\s*(loi|ordonnance|d[ée]cret)\s*(?:n\s*[°º]\s*)?(\d{1,4})\s*[-–/.]\s*(\d{2,4})", re.I)
TAG = "rule-notamment"
TASH = re.compile("[\u064B-\u0652\u0640]")
DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
RX_AR = re.compile(r"(?:يلغي|تلغى|ألغيت|يلغى|تلغي)[^.]{0,80}?(?:المخالفة|المنافية)[^.]{0,40}?(?:و\s*خاصة|وخصوصا|ولا\s*سيما|لا\s*سيما|خاصة)\s*"
                   r"(?:أحكام\s*)?(القانون النظامي|الأمر القانوني|أمر قانوني|القانون|قانون|المرسوم|مرسوم|الأمر|المقرر|مقرر)\s*(?:رقم|ر)?\s*:?\s*(\d{1,4})\s*[-–/.]\s*(\d{2,4})")
AR_TYPE = {"القانون النظامي": "loi", "القانون": "loi", "قانون": "loi", "المرسوم": "décret", "مرسوم": "décret", "الأمر القانوني": "ordonnance",
           "أمر قانوني": "ordonnance", "الأمر": "ordonnance", "المقرر": "arrêté", "مقرر": "arrêté"}


DATE_FR = re.compile(r"^\s*(?:modifi[ée]e?s?\s*,?\s*)?(?:du|en\s+date\s+du)\s+(\d{1,2}\s*(?:er)?\s*[^\d\s,;.]{3,}\s*\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})", re.I)
DATE_AR = re.compile(r"^\s*(?:مكرر\s*)?(?:ال)?(?:صادر|مؤرخ)?\s*(?:بتاريخ|في)\s*(\d{1,2}\s*[^\d\s,،;.]{3,}\s*\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{4})")


def clause_date(after, lang):
    """The named act's date as the clause prints it right after its number ("… n° 85-190 du 25 septembre 1985", "… رقم 320 - 79 الصادر بتاريخ
    20 نوفمبر 1979"). It is the event's target_date: legal_graph.status_at uses it to tell homonyms apart (an act more than 3 days away is
    another act). Not printed -> None (applies to the act with that type, number and year). 27 Nov: the first version took the date from the
    index, which differs between the two editions of 176 acts, and 6 statuses were lost."""
    import datetime
    from act_index import parse_date
    m = (DATE_FR if lang == "fr" else DATE_AR).match(after)
    if not m:
        return None
    s2 = re.sub(r"([^\d\s])(?=\d)", r"\1 ", re.sub(r"(\d)(?=[^\d\s])", r"\1 ", re.sub(r"(\d)\s*er\b", r"\1", m.group(1))))
    d = parse_date(s2, lang)
    try:
        return datetime.date.fromisoformat(d).isoformat() if d else None
    except ValueError:
        return None


def number_year(a, b):
    if len(a) == 4 and len(b) <= 4:
        return int(b), a
    if len(b) == 4:
        return int(a), b
    if len(a) == 2 and len(b) == 3:
        return int(b), ("19" if int(a) > 30 else "20") + a
    if len(a) == 3 and len(b) == 2:
        return int(a), ("19" if int(b) > 30 else "20") + b
    return None


def main():
    db = next((x for x in sys.argv[1:] if not x.startswith("--")), os.path.join(D, "legal_graph.sqlite"))
    dry = "--dry" in sys.argv
    c = sqlite3.connect(db)
    for rid, k, meth in c.execute("select rowid, kind, method from event where method like '%| superseded: rule event%'").fetchall():
        c.execute("update event set kind=?, method=? where rowid=?", (k.replace("_unverified", ""), re.sub(r" \| superseded: rule event[^|]*", "", meth), rid))
    c.execute("delete from event where method like ?", (TAG + "%",))
    acts, own = {}, {}
    for aid, tc, n, y in c.execute("select act_id, type_class, number, number_year from work"):
        if str(n).isdigit():
            acts.setdefault((tc, int(n), str(y)), aid)
            own[aid] = (tc, int(n), str(y))
    date = dict(c.execute("select act_id, date from work"))
    have = {(a, tc, int(n), str(y)) for a, tc, n, y in c.execute("select act_id, target_class, target_number, target_year from event where kind like 'repeals%' "
                                                                  "and kind not like '%unverified' and method not like ?", (TAG + "%",)) if str(n).isdigit()}
    twin = dict(c.execute("select act_id, twin_act_id from work"))
    new, stats = [], collections.Counter()
    def clauses():
        for aid, n, txt in c.execute("select act_id, art_no, text from article where act_id like 'fr:%' or act_id like 'ar:%'"):
            if aid.startswith("fr:"):
                for m in RX.finditer(txt or ""):
                    yield aid, n, txt, m, m.group(1).lower().replace("é", "e").replace("decret", "décret")
            else:
                t = TASH.sub("", txt or "").translate(DIG)
                for m in RX_AR.finditer(t):
                    yield aid, n, t, m, AR_TYPE.get(m.group(1))

    for aid, n, txt, m, tc in clauses():
            ny = number_year(m.group(2), m.group(3)) if tc else None
            if not ny:
                stats["ambiguous number"] += 1; continue
            num, yr = ny
            if (tc, num, yr) not in acts:
                stats["named act not in the index"] += 1; continue
            if own.get(aid) == (tc, num, yr):
                stats["names itself"] += 1; continue
            if (aid, tc, num, yr) in have or (twin.get(aid), tc, num, yr) in have:
                stats["already an event"] += 1; continue
            q = txt[max(0, m.start() - 20):m.end() + 60].replace("\n", " ")
            new.append(("repeals_contrary", aid, tc, str(num), yr, None, date.get(aid), json.dumps({"quote": q, "article": n}, ensure_ascii=False),
                        1.0, TAG, clause_date(txt[m.end():m.end() + 60], "fr" if aid.startswith("fr:") else "ar")))
            have.add((aid, tc, num, yr)); stats["new event"] += 1
    sup = []
    issue_date = dict(c.execute("select w.act_id, i.pub_date from work w join issue i on i.file=w.file"))
    for e in new:
        _, aid, tc, num, yr, _, d, _, _, _, _ = e
        d = d or issue_date.get(aid)
        if not d:
            continue
        for rid, k, _a2, d2, meth in c.execute("select rowid, kind, act_id, date, method from event where target_class=? and cast(target_number as int)=? and target_year=? "
                                              "and kind like 'repeals%' and kind not like '%unverified' and method like '%acting act uncertain%'", (tc, int(num), yr)):
            if d2 and abs((__import__("datetime").date.fromisoformat(d2) - __import__("datetime").date.fromisoformat(d)).days) <= 31:
                sup.append((k + "_unverified", (meth or "") + f" | superseded: rule event from {aid}", rid))
    stats["uncertain events superseded"] = len(sup)
    print(dict(stats))
    if not dry:
        c.executemany("insert into event (kind, act_id, target_class, target_number, target_year, target_article, date, source, confidence, method, target_date) "
                      "values (?,?,?,?,?,?,?,?,?,?,?)", new)
        c.executemany("update event set kind=?, method=? where rowid=?", sup)
        c.commit()
    print(f"rule events: {len(new)} new repeal events, {len(sup)} uncertain events superseded{' (dry run)' if dry else ''} -> {db}")
    return new


if __name__ == "__main__":
    main()
