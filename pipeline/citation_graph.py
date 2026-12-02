"""The law as a graph (free, rules only, rebuilt from legal_graph.sqlite + acts.sqlite).

Nodes: one per legal act (FR and AR editions of the same act merged through `work.twin_act_id`).
Edges:
  cites      act A's visa lines ("Vu …", "بناء على / بمقتضى …") name act B: B is A's legal basis
  refers     act A's articles name act B ("en application du décret n° …"). The JO usually prints acts WITHOUT their visas
             (measured: only 290 of 4,846 long French decrees contain "vu"), so most links are of this kind
  amends / completes / repeals / repeals_contrary   from legal_graph.event (Sonnet article-level + title wording)
Every edge keeps its proof: the visa line (or the event quote) and the page.

Resolution of a citation "décret n° 2005-122 du 19 septembre 2005" to an act:
  - key (type, number, year) -> candidate acts in the index;
  - if the visa line carries a date, keep the candidate within 3 days of it (same rule as status_at); otherwise keep the key only if
    every candidate has the same date (no homonym); else the edge stays UNRESOLVED (target kept as text, never guessed).

Output: 08-journal-officiel-texte/graph.sqlite
  node(node_id, act_ids, type_class, number, number_year, date, title, sector, issuer, file, page, n_articles,
       cited_by, cites, amended_by, repealed int, pagerank)
  edge(kind, src, dst, dst_key, dst_date, resolved int, proof, file, page)
Usage: uv run -q --with networkx python citation_graph.py
"""
import collections, os, re, sqlite3, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from act_index import REF, REF_CLASS, split_num, DIG, parse_date
from live_view import live_articles

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
VISA = re.compile(r"^\s*(?:[-–•]\s*)?(?:vu\b|بناء على|بمقتضى|وبناء على|وبمقتضى|و\s*بناء على)", re.I)
DATE_AFTER = re.compile(r"^\s*(?:du|en date du|الصادر بتاريخ|الصادر في|المؤرخ في|بتاريخ|الصادرة بتاريخ|الصادر)\s*([^,;،؛]{6,40})", re.I)
TOC = re.compile(r"\.{5,}|…{2,}|(?:\.\s){4,}|[AÂ]ctes\s+divers|SOMMAIRE|فهرس|المحتويات|(?:\b\d{2,4}\s+){3,}\d{2,4}\b", re.I)
HEADING = re.compile(r"^(?:Loi|Décret|Decret|Arrêté|Arrete|Ordonnance|LOI|DECRET|DÉCRET|ARRETE|ARRÊTÉ|ORDONNANCE)\b")
BIS = re.compile(r"^\s*(?:/\S+\s*)?(?:bis|ter|المكرر|مكرر)\b", re.I)
RANK = {"loi": 3, "ordonnance": 3, "décret": 2, "arrêté": 1, "décision": 0}


def norm_key(m_type, m_num):
    n, y, _ = split_num(m_num, None)
    parts = [x for x in re.split(r"\s*[-–/.]\s*", m_num.strip()) if x]
    if y is None and len(parts) == 2 and all(x.isdigit() for x in parts):
        a_, b_ = parts
        if len(a_) == 2 and len(b_) >= 2:
            y, n = ("19" if int(a_) > 40 else "20") + a_, b_.lstrip("0") or "0"
        elif len(b_) == 2:
            y, n = ("19" if int(b_) > 40 else "20") + b_, a_.lstrip("0") or "0"
    return REF_CLASS.get(m_type.lower(), m_type.lower()), n, y


def main():
    from datetime import date as _d
    import networkx as nx
    G = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
    A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    meta = {r[0]: r[1:] for r in A.execute("select act_id, issuer, sector from act")}
    W = {}
    for aid, ed, tc, num, yr, date, title, f, p, twin in G.execute(
            "select act_id, edition, type_class, number, number_year, date, title, file, page, twin_act_id from work"):
        W[aid] = (ed, tc, num, yr, date, title, f, p, twin)
    def iso(x):
        try:
            return _d.fromisoformat(x) if x else None
        except ValueError:
            return None

    def close(a, b):
        a, b = iso(a), iso(b)
        return bool(a and b and abs((a - b).days) <= 3)

    canon = {}
    for aid, w in W.items():
        twin = w[8]
        same_issue = bool(twin and twin in W and w[6] and W[twin][6] and re.sub(r"-(?:ar|fr)\.pdf$", ".pdf", w[6]) == re.sub(r"-(?:ar|fr)\.pdf$", ".pdf", W[twin][6]))
        canon[aid] = (twin if (twin and w[0] == "ar" and twin in W and (close(w[4], W[twin][4]) or same_issue)) else aid)
    by_key = collections.defaultdict(set)
    for aid, w in W.items():
        if w[3]:
            by_key[(w[1], str(w[2]), str(w[3]))].add(canon[aid])
    ndate = {aid: W[aid][4] for aid in set(canon.values())}
    plain_node = {canon[aid] for aid in W if "@" not in aid}

    def resolve(key, d, src_date=None):
        c = {x for x in by_key.get(key, set()) if not (src_date and iso(ndate.get(x)) and iso(src_date) and iso(ndate[x]) > iso(src_date))}
        d = d if iso(d) else None
        if not c:
            return None
        if d:
            near = [x for x in c if iso(ndate.get(x)) and abs((iso(ndate[x]) - iso(d)).days) <= 3]
            if len(near) > 1:
                gaps = sorted((abs((iso(ndate[x]) - iso(d)).days), x) for x in near)
                if gaps[0][0] < gaps[1][0]:
                    return gaps[0][1]
                tied = [x for g, x in gaps if g == gaps[0][0] and x in plain_node]
                return tied[0] if len(tied) == 1 else None
            return near[0] if len(near) == 1 else None
        c = {x for x in c if x in plain_node} or c
        dates = {ndate.get(x) for x in c}
        return min(c, key=lambda x: (not x.startswith("fr:"), x)) if len(dates) == 1 else None

    edges, seen = [], set()
    n_visa = 0
    n_body = 0
    for aid, text, ps in G.execute("select act_id, text, page_start from act_text"):
        src = canon[aid]; w = W[aid]
        if not w[3]:
            continue
        lines = text.split("\n")
        visa = [l for l in lines if VISA.match(l)]
        body = "\n".join(l for l in lines[1:] if not VISA.match(l))
        body = re.sub(r"-\n(?=\S)", "", body).replace("\n", " ")
        units = [("cites", l) for l in visa] + [("refers", body)]
        n_visa += len(visa); n_body += 1
        for ekind, line in units:
            L = line.translate(DIG)
            for m in REF.finditer(L):
                ctx = L[max(0, m.start() - 100):m.end() + 160]
                if TOC.search(ctx):
                    continue
                if ekind == "refers" and HEADING.match(m.group(1)) and not re.search(r"\b(?:du|le|au|par|des|de|et|ou|à|en|vertu|application)\s*$", L[max(0, m.start() - 15):m.start()], re.I):
                    continue
                if BIS.match(L[m.end():]):
                    continue
                key = norm_key(m.group(1), m.group(2))
                if not key[2]:
                    continue
                dm = DATE_AFTER.match(L[m.end():])
                d = None
                if dm:
                    try:
                        d = parse_date(dm.group(1), "ar" if re.search(r"[؀-ۿ]", dm.group(1)) else "fr")
                    except Exception:
                        d = None
                    if not d:
                        continue
                keys = [key]
                pp = [x for x in re.split(r"\s*[-–/.]\s*", m.group(2).strip()) if x]
                if len(pp) == 2 and all(len(x) == 2 and x.isdigit() for x in pp):
                    alt = (key[0], pp[1].lstrip("0") or "0", ("19" if int(pp[0]) > 40 else "20") + pp[0])
                    alt2 = (key[0], pp[0].lstrip("0") or "0", ("19" if int(pp[1]) > 40 else "20") + pp[1])
                    keys = [alt, alt2]
                hits = {resolve(k_, d, w[4]) for k_ in keys} - {None}
                dst = hits.pop() if len(hits) == 1 else None
                if dst == src or (dst and dst == w[8]):
                    continue
                k = (ekind, src, dst or "|".join(key))
                if k in seen or ("cites", src, dst or "|".join(key)) in seen:
                    continue
                seen.add(k)
                proof = line.strip()[:300] if ekind == "cites" else L[max(0, m.start() - 120):m.end() + 120].strip()
                edges.append((ekind, src, dst, "|".join(key), d, int(dst is not None), proof, w[6], ps))
    for kind, aid, tc, tn, ty, d, quote, tdate in G.execute(
            "select kind, act_id, target_class, target_number, target_year, date, source, target_date from event "
            "where kind in ('amends','completes','repeals','repeals_contrary') and target_number is not null"):
        if aid not in canon:
            continue
        src = canon[aid]; key = (tc, str(tn), str(ty))
        dst = resolve(key, tdate, W[aid][4])
        k = (kind, src, dst or "|".join(key))
        if k in seen or dst == src or (dst and dst == W[aid][8]):
            continue
        seen.add(k)
        edges.append((kind, src, dst, "|".join(key), tdate, int(dst is not None), (quote or "")[:300], W[aid][6], W[aid][7]))

    narts = collections.Counter(canon[a] for (a,) in G.execute("select act_id from article") if a in canon)
    cnt = collections.defaultdict(collections.Counter)
    g = nx.DiGraph()
    for e in edges:
        kind, s, t, res = e[0], e[1], e[2], e[5]
        if res:
            cnt[t]["in_" + kind] += 1; cnt[s]["out_" + kind] += 1
            if kind in ("cites", "refers"):
                g.add_edge(s, t)
    pr = nx.pagerank(g, alpha=0.85) if g.number_of_edges() else {}
    out = os.environ.get("SANAD_GRAPH_OUT") or os.path.join(D, "graph.sqlite")
    if os.path.exists(out):
        os.replace(out, out + ".prev")
    o = sqlite3.connect(out)
    o.execute("create table node(node_id primary key, act_ids, type_class, number, number_year, date, title, sector, issuer, file, page int,"
              " n_articles int, cited_by int, cites int, amended_by int, repealed int, pagerank real)")
    o.execute("create table edge(kind, src, dst, dst_key, dst_date, resolved int, proof, file, page int)")
    members = collections.defaultdict(list)
    for aid in W:
        members[canon[aid]].append(aid)
    rows = []
    for nid, ids in members.items():
        w = W[nid]; iss, sec = meta.get(nid, (None, None))
        if not sec:
            for x in ids:
                if meta.get(x, (None, None))[1]:
                    iss, sec = meta[x]; break
        c = cnt[nid]
        rows.append((nid, ",".join(sorted(ids)), w[1], w[2], w[3], w[4], w[5], sec, iss, w[6], w[7], narts[nid],
                     c["in_cites"] + c["in_refers"], c["out_cites"] + c["out_refers"], c["in_amends"] + c["in_completes"], int(c["in_repeals"] > 0), pr.get(nid, 0.0)))
    o.executemany("insert into node values (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
    o.executemany("insert into edge values (?,?,?,?,?,?,?,?,?)", edges)
    o.execute("create index e_src on edge(src)"); o.execute("create index e_dst on edge(dst)"); o.execute("create index e_kind on edge(kind)")
    o.commit()
    ek = collections.Counter((e[0], e[5]) for e in edges)
    print(f"{len(rows)} nodes; visa lines {n_visa}; edges:", {f"{k}{'' if r else ' (unresolved)'}": v for (k, r), v in sorted(ek.items())})


if __name__ == "__main__":
    main()
