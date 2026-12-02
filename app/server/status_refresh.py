"""Prepared answers store the status lines computed when they were written. When the status engine improves (26 Nov, D6: 1,093 change
events dated, 164 statuses changed), a stored line can contradict the live act card. This recomputes each stored "STATUT À LA DATE DU"
line with the live engine, same wording as legal_agent.py, and keeps any other line unchanged. The answer text itself is never edited
(it is a verified record); when the recomputed status differs from the stored one, a note says so.
"""
import re

import legal_graph

LABEL = {"repealed": "ABROGÉ", "partly_repealed_contrary_provisions": "ABROGÉ EN PARTIE (dispositions contraires)", "amended": "MODIFIÉ",
         "presumed_in_force": "PRÉSUMÉ EN VIGUEUR (aucune abrogation trouvée dans l'index)", "not_yet_published": "PAS ENCORE PUBLIÉ"}
BACK = {"ABROGÉ": "repealed", "ABROGÉ EN PARTIE": "partly_repealed_contrary_provisions", "MODIFIÉ": "amended", "PRÉSUMÉ EN VIGUEUR": "presumed_in_force",
        "PAS ENCORE PUBLIÉ": "not_yet_published"}
RX = re.compile(r"^STATUT À LA DATE DU (\S+) : (\S+) (\d+)-(\d{4})(@\d{4}-\d{2}-\d{2}(?:~\d+)?)? \((FR|AR)\) → (.+?)\. Preuves : ")


def refresh(lines, con, today):
    """(new lines, changed count). con = read-only legal_graph connection."""
    out, changed = [], 0
    for l in lines or []:
        m = RX.match(l)
        if not m:
            out.append(l); continue
        when, tc, n, y, at, ed, lab = m.groups()
        date = when if re.match(r"\d{4}-\d\d-\d\d$", when) else today
        aid = f"{ed.lower()}:{tc}:{n}-{y}{at or ''}"
        st = legal_graph.status_at(con, aid, date)
        old = next((v for k, v in BACK.items() if lab.startswith(k)), None)
        if st["status"] == "unknown" or st["status"] == old:
            out.append(l); continue
        changed += 1
        out.append(f"STATUT À LA DATE DU {when} : {tc} {n}-{y}{at or ''} ({ed}) → {LABEL.get(st['status'], st['status'])}. Preuves : "
                   + " ; ".join(st["evidence"][:3]) + " [recalculé avec l'index des statuts du 26 nov. 2026 ; réponse rédigée avec l'ancien statut]")
    return out, changed


LINE_ACT = (re.compile(r"^STATUT À LA DATE DU \S+ : (\S+) (\d+)-(\d{4})(?:@[\d~-]+)? \((?:FR|AR)\)"), re.compile(r"^STATUT: (\S+) (\d+)-(\d{4})(?:@[\d~-]+)? \("))


def _line_act(l):
    for rx in LINE_ACT:
        m = rx.match(l)
        if m:
            return (m.group(1), int(m.group(2)), m.group(3))
    return None


def _named(answer, n, y):
    sep = r"\s*[-/–.]\s*"
    return re.search(rf"(?<!\d)0*{n}{sep}(?:{y}|{y[2:]})(?!\d)|(?<!\d)(?:{y}|{y[2:]}){sep}0*{n}(?!\d)", answer) is not None


def keep_cited(lines, answer, sources, con):
    """(lines kept, dropped count). sources = the answer's raw sources (dict with source/file and page), cited as [1-based index]."""
    if not lines:
        return lines or [], 0
    cited = {int(x) for x in re.findall(r"\[(\d{1,2})(?=\s*[\],،:;])", answer or "")}
    keys = set()
    for i in cited:
        if not 1 <= i <= len(sources or []) or not isinstance(sources[i - 1], dict):
            continue
        s = sources[i - 1]
        f, p = s.get("source") or s.get("file"), s.get("page")
        if not f or not str(p or "").isdigit():
            continue
        for tc, n, y in con.execute("select w.type_class, w.number, w.number_year from work w join act_text a using(act_id) "
                                    "where w.file=? and ? between a.page_start and a.page_end", (f, int(p))):
            if str(n).isdigit():
                keys.add((tc, int(n), str(y)))
    out = [l for l in lines if (k := _line_act(l)) is None or k in keys or _named(answer or "", k[1], k[2])]
    return out, len(lines) - len(out)
