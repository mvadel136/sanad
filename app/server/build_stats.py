"""Numbers for the Explore screen, computed from the rebuilt databases (free, ~3 min). Output: web/data/stats.json
Every figure is a COUNT over our index, with the method stated next to it in the app; nothing is estimated.
The "ds" block (Explore > Data) is computed here too, by design/v2/data-science/tools/compute_stats.py (read-only SQL + networkx).
Usage: nice uv run -q --with networkx --with snowballstemmer python server/build_stats.py
"""
import collections, json, os, re, sqlite3, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from titles import clean_title

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
FIND = os.path.join(os.environ.get("SANAD_FINDINGS") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings"), "verified.jsonl")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "data", "stats.json")
DS_SCRIPT = os.path.join(ROOT, "design", "v2", "data-science", "tools", "compute_stats.py")
SIG_SINCE = 2000
SINCE = 1990


def live_articles(con):
    if con.execute("select 1 from main.sqlite_master where name='article_superseded'").fetchone():
        con.execute("create temp view if not exists article as select rowid as rowid, act_id, art_no, label, page, text from main.article "
                    "where rowid not in (select rowid from main.article_superseded)")
    return con


def db(n):
    c = sqlite3.connect(f"file:{os.path.join(D, n)}?mode=ro", uri=True)
    return live_articles(c) if n == "legal_graph.sqlite" else c


def order(h):
    m = re.search(r"(\d{1,4})\s*[-–/]\s*(\d{1,4})", h or "")
    if not m:
        return None
    x, y = m.groups()
    if len(x) == 4 and x[:2] in ("19", "20"):
        return "Y-N"
    if len(y) == 4 and y[:2] in ("19", "20"):
        return "N-Y"
    return None


def data_science():
    """Explore > Data: the statistics of the data-science charts (web/viz/dsCharts.js), computed now by compute_stats.py.
    The script runs in its own namespace with __file__ in a temporary folder, so the extra-stats.json it writes at the end
    lands there and is deleted (nothing is written next to the script, nor into the app). It imports two modules of the
    pipeline folder (read only): no bytecode is written there. Only the values the charts read are kept, lists trimmed to
    what is drawn. proposal.hand_check (read by hand) and measured.from_phase_reports (copied from PHASE-REPORTS.md) are
    kept as the script stores them; "methods" says so, and the page says it under the chart."""
    import tempfile
    src = open(DS_SCRIPT, encoding="utf-8").read()
    path0, dwb = list(sys.path), sys.dont_write_bytecode
    with tempfile.TemporaryDirectory() as tmp:
        os.makedirs(os.path.join(tmp, "tools"))
        g = {"__name__": "sanad_compute_stats", "__file__": os.path.join(tmp, "tools", "compute_stats.py")}
        sys.dont_write_bytecode = True
        try:
            exec(compile(src, DS_SCRIPT, "exec"), g)
        finally:
            sys.dont_write_bytecode = dwb; sys.path[:] = path0
    R = g["S"]
    V = {k: v["value"] for k, v in R.items()}
    ga, hc = V["graph.analysis"], V["proposal.hand_check"]["test"]
    pick = lambda d, ks: {k: d[k] for k in ks}
    keep = lambda rows, ks: [pick(r, ks) for r in rows]
    def cut(t, n=90):
        t = clean_title(t) or ""
        return t if len(t) <= n else t[:n].rsplit(" ", 1)[0].rstrip(" ,;:-") + " …"
    hub = lambda r: {**pick(r, ("node_id", "type_class", "number", "number_year", "date", "cited_by", "pagerank_x1000")), "title": cut(r["title"])}
    ds = {
        "nodes.total": V["nodes.total"],
        "nodes.by_type": V["nodes.by_type"],
        "edges.total": V["edges.total"],
        "edges.by_kind": V["edges.by_kind"],
        "graph.analysis": pick(ga, ("connected_nodes", "pct_connected", "largest_component", "in_degree_log2_bins", "in_degree_bins_all",
                                    "out_degree_bins_all", "max_in_degree", "max_out_degree", "connected_by_decade", "changes_by_decade_kind")),
        "hubs.cited_thresholds": V["hubs.cited_thresholds"],
        "hubs.top_cited": [hub(r) for r in V["hubs.top_cited"][:12]],
        "hubs.top_pagerank": [r["node_id"] for r in V["hubs.top_pagerank"]],
        "class.sector_nodes": V["class.sector_nodes"],
        "proposal.subject_rules_v2": pick(V["proposal.subject_rules_v2"], ("nodes", "covered", "pct_covered", "per_subject_first_rule")),
        "proposal.hand_check": {"test": pick(hc, ("sample", "n", "labelled", "labelled_right", "no_rule_but_individual", "precision_pct", "precision_ci95"))},
        "measured.from_phase_reports": {"issuer_precision": V["measured.from_phase_reports"]["issuer_precision"]},
        "quality.digits_by_decade_edition": V["quality.digits_by_decade_edition"],
        "quality.nodes_by_decade": keep(V["quality.nodes_by_decade"], ("decade", "nodes", "pct_dated", "pct_with_articles")),
        "twins.coverage_by_decade": V["twins.coverage_by_decade"],
        "twins.coverage_by_decade_ar": V["twins.coverage_by_decade_ar"],
        "nodes.ordinance_vs_law_by_decade": V["nodes.ordinance_vs_law_by_decade"],
        "nodes.eighties_laws_ordinances": pick(V["nodes.eighties_laws_ordinances"], ("lois_numbered_1980s", "ordonnance_titles_naming_military_committee", "lois_in_1980s_issues")),
    }
    ds["methods"] = {k: R[k]["method"] for k in ds}
    ds["script"] = os.path.relpath(DS_SCRIPT, ROOT)
    return ds


def main():
    G, A, L, GR = db("gazette.sqlite"), db("acts.sqlite"), db("legal_graph.sqlite"), db("graph.sqlite")
    S = {}
    S["totals"] = {
        "pages": G.execute("select count(*) from page").fetchone()[0],
        "gazette_pages": G.execute("select count(*) from page where file like 'mauritanie-jo%'").fetchone()[0],
        "gazette_files": G.execute("select count(distinct file) from page where file like 'mauritanie-jo%'").fetchone()[0],
        "other_docs": G.execute("select count(distinct file) from page where file not like 'mauritanie-jo%'").fetchone()[0],
        "other_pages": G.execute("select count(*) from page where file not like 'mauritanie-jo%'").fetchone()[0],
        "files": G.execute("select count(distinct file) from page").fetchone()[0],
        "acts": L.execute("select count(*) from work").fetchone()[0],
        "texts_merged": GR.execute("select count(*) from node").fetchone()[0],
        "articles": L.execute("select count(*) from article").fetchone()[0],
        "twins": L.execute("select count(*) from work where edition='fr' and twin_act_id in (select act_id from work where edition='ar')").fetchone()[0],
        "references": GR.execute("select count(*) from edge where resolved=1 and kind in ('cites','refers')").fetchone()[0],
        "changes": GR.execute("select count(*) from edge where resolved=1 and kind in ('amends','completes','repeals','repeals_contrary')").fetchone()[0],
        "first_year": G.execute("select min(year) from page where year glob '[12][0-9][0-9][0-9]'").fetchone()[0],
        "last_year": G.execute("select max(year) from page where year glob '[12][0-9][0-9][0-9]'").fetchone()[0],
    }
    Y0, Y1 = int(S["totals"]["first_year"]), int(S["totals"]["last_year"])
    py = collections.defaultdict(lambda: {"fr": 0, "ar": 0})
    for y, lang, n in G.execute("select year, lang, count(*) from page where file like 'mauritanie-jo%' and year glob '[12][0-9][0-9][0-9]' group by year, lang"):
        py[int(y)]["ar" if lang == "ar" else "fr"] += n
    S["pages_by_year"] = [{"year": y, **py[y]} for y in sorted(py)]
    S["pages_by_year_left_out"] = {"no_year": S["totals"]["gazette_pages"] - sum(r["fr"] + r["ar"] for r in S["pages_by_year"])}
    grp = {"loi": "laws", "ordonnance": "laws", "décret": "decrees", "arrêté": "orders", "décision": "decisions"}
    dec = collections.defaultdict(collections.Counter)
    left = collections.Counter()
    for tc, yr in GR.execute("select type_class, number_year from node"):
        y = int(yr) if re.fullmatch(r"[12]\d{3}", str(yr or "")) else None
        if y is None or not Y0 <= y <= Y1:
            left["no_year"] += 1
        elif tc not in grp:
            left["other_types"] += 1
        else:
            dec[(y // 10) * 10][grp[tc]] += 1
    S["texts_by_decade"] = [{"decade": d, **dict(dec[d])} for d in sorted(dec)]
    S["texts_by_decade_left_out"] = {"no_year": left["no_year"], "other_types": left["other_types"]}

    def top(col, n):
        out = []
        for nid, tc, num, yr, date, title, v, f, p in GR.execute(
                f"select node_id, type_class, number, number_year, date, title, {col}, file, page from node where {col} > 0 order by {col} desc limit ?", (n,)):
            out.append({"act_id": nid, "type": tc, "number": num, "year": yr, "date": date, "title": (clean_title(title) or "")[:140], "n": v, "file": f, "page": p})
        return out
    S["most_cited"] = top("cited_by", 12)
    S["most_amended"] = top("amended_by", 10)
    occ = collections.defaultdict(dict)
    from datetime import date as _d
    for tc, num, yr, date, h in A.execute("select type_class, number, number_year, date, heading from occurrence where in_contents=0 and date is not null "
                                          "and number_year >= ? and type_class='décret' and edition='fr'", (str(SINCE),)):
        hh = (h or "").lstrip()
        if hh[:1].isupper():
            occ[(num, yr)].setdefault(date, set()).add(order(h))
    pairs = diff = same = 0
    for k, ds in occ.items():
        dd = sorted(ds)
        try:
            far = len(dd) >= 2 and (_d.fromisoformat(dd[-1]) - _d.fromisoformat(dd[0])).days > 3
        except ValueError:
            far = False
        if far:
            pairs += 1
            o1, o2 = {x for x in ds[dd[0]] if x}, {x for x in ds[dd[-1]] if x}
            if o1 and o2:
                diff += o1.isdisjoint(o2); same += not o1.isdisjoint(o2)
    sig = collections.Counter()
    for aid, h in A.execute("select a.act_id, o.heading from act a join occurrence o on o.file=a.file and o.page=a.page and o.line=a.line "
                            "where a.edition='fr' and a.type_class='décret' and a.number_year>=?", (str(SIG_SINCE),)):
        o = order(h)
        t = L.execute("select text from act_text where act_id=?", (aid,)).fetchone()
        if not o or not t:
            continue
        tail = t[0][-700:]
        pm = bool(re.search(r"Le\s+Premier\s+Ministre\s*\n?\s*[A-Z]", tail)); pr = bool(re.search(r"Le\s+Pr[ée]sident\s+de\s+la\s+R[ée]publique\s*\n?\s*[A-Z]", tail))
        if pm != pr:
            sig[(o, "PM" if pm else "PR")] += 1
    S["decree_series"] = {"since": SINCE, "signed_since": SIG_SINCE, "pairs": pairs, "different_format": diff, "same_format": same,
                          "signed": {"number_year": {"PR": sig[("N-Y", "PR")], "PM": sig[("N-Y", "PM")]},
                                     "year_number": {"PR": sig[("Y-N", "PR")], "PM": sig[("Y-N", "PM")]}}}
    import networkx as nx
    meta = {r[0]: r[1:] for r in GR.execute("select node_id, type_class, number, number_year, date, title, cited_by from node")}
    hubs = [r[0] for r in GR.execute("select node_id from node where type_class in ('loi','ordonnance','décret') order by cited_by desc limit 14")]
    keep, E = set(hubs), collections.Counter()
    for h in hubs:
        nb = GR.execute("select e.src, e.kind, count(*) from edge e join node n on n.node_id=e.src where e.dst=? and e.resolved=1 "
                        "and n.type_class in ('loi','ordonnance','décret') and e.src != e.dst group by e.src, e.kind "
                        "order by (e.kind in ('amends','completes','repeals','repeals_contrary')) desc, n.cited_by desc limit 4", (h,)).fetchall()
        for src, kind, n in nb:
            keep.add(src); E[(src, h, "change" if kind in ("amends", "completes", "repeals", "repeals_contrary") else "ref")] += n
    for a, b, kind in GR.execute("select src, dst, kind from edge where resolved=1"):
        if a in keep and b in keep and a != b:
            E[(a, b, "change" if kind in ("amends", "completes", "repeals", "repeals_contrary") else "ref")] += 0
    g = nx.Graph(); g.add_nodes_from(keep); g.add_edges_from((a, b) for a, b, _ in E)
    import math
    comps = sorted(nx.connected_components(g), key=lambda c: -max(meta[x][5] or 0 for x in c))
    CW, CH, pos = 190, 170, {}
    big = [c for c in comps if len(c) > 10]; small = [c for c in comps if len(c) <= 10]
    y0 = 0
    cells = []
    for c in big:
        cells.append((c, 0, y0, 2 * CW, 340)); y0 += 340
    for ci, c in enumerate(small):
        cells.append((c, (ci % 2) * CW, y0 + (ci // 2) * CH, CW, CH))
    for comp, ox, oy, cw, ch in cells:
        sub = g.subgraph(comp)
        if len(comp) == 1:
            pos[next(iter(comp))] = (ox + cw / 2, oy + ch / 2); continue
        lay = nx.kamada_kawai_layout(sub) if len(comp) > 2 else nx.spring_layout(sub, seed=7)
        xs_ = [v[0] for v in lay.values()]; ys_ = [v[1] for v in lay.values()]
        sx = max(xs_) - min(xs_) or 1; sy = max(ys_) - min(ys_) or 1
        for k_, (x_, y_) in lay.items():
            pos[k_] = (ox + 30 + (x_ - min(xs_)) / sx * (cw - 60), oy + 34 + (y_ - min(ys_)) / sy * (ch - 60))
    H_ = y0 + math.ceil(len(small) / 2) * CH
    S["network"] = {"nodes": [{"id": k, "type": meta[k][0], "number": meta[k][1], "year": meta[k][2], "date": meta[k][3],
                               "title": (clean_title(meta[k][4]) or "")[:90], "cited_by": meta[k][5], "hub": k in hubs,
                               "x": round(pos[k][0], 1), "y": round(pos[k][1], 1)} for k in keep],
                    "edges": [{"a": a, "b": b, "kind": k} for (a, b, k) in E], "width": 2 * CW, "height": H_}
    held = {"fr": {}, "ar": {}}
    for (f,) in G.execute("select distinct file from page"):
        m = re.match(r"mauritanie-jo-+(\d{4})-(\d+)(?:-(\d+))?(.*)\.pdf$", f)
        if not m:
            continue
        y, a_, b_, rest = m.groups()
        nums = range(int(a_), int(b_) + 1) if b_ and 0 < int(b_) - int(a_) < 6 else [int(a_)]
        for n in nums:
            held["ar" if "-ar" in rest else "fr"][n] = int(y)
    cov = {}
    for ed, h in held.items():
        lo, hi = min(h), max(h)
        miss = []
        for n in range(lo, hi + 1):
            if n not in h:
                before = max((k for k in h if k < n), default=None); after = min((k for k in h if k > n), default=None)
                yrs = sorted({h[k] for k in (before, after) if k is not None})
                miss.append({"number": n, "year_between": yrs})
        per_year = collections.Counter(h.values())
        cov[ed] = {"first": lo, "last": hi, "held": len(h), "expected": hi - lo + 1, "missing": miss,
                   "per_year": [{"year": y, "issues": per_year[y]} for y in sorted(per_year)]}
    S["coverage"] = cov
    life = collections.defaultdict(collections.Counter); kinds = collections.Counter(); acts_changed = set(); arts_changed = set()
    for kind, d, tc, tn, ty, ta in L.execute("select kind, date, target_class, target_number, target_year, target_article from event "
                                             "where kind in ('amends','completes','repeals','repeals_contrary')"):
        kinds[kind] += 1; acts_changed.add((tc, tn, ty))
        if ta:
            arts_changed.add((tc, tn, ty, ta))
        if d and d[:4].isdigit() and Y0 <= int(d[:4]) <= Y1:
            life[(int(d[:4]) // 10) * 10][kind] += 1
    S["life"] = {"kinds": dict(kinds), "acts_changed": len(acts_changed), "articles_changed": len(arts_changed),
                 "by_decade": [{"decade": k, **dict(v)} for k, v in sorted(life.items())]}
    F = [json.loads(l) for l in open(FIND)]
    words = {f["check"] for f in F if f.get("kind") == "same_sentence_words_digits_differ"}
    c1 = [f for f in F if f["check"] in ("C1_fr_ar_date", "C3_fr_ar_amount") or f["check"] in words]
    S["findings"] = {"checked": len(c1), "confirmed": sum(f["status"] == "CONFIRMED" for f in c1),
                     "rejected": sum(f["status"] == "REJECTED" for f in c1), "unclear": sum(f["status"] == "UNCLEAR" for f in c1),
                     "kinds": dict(collections.Counter(f.get("kind") for f in c1 if f["status"] == "CONFIRMED"))}
    r = GR.execute("select count(*), sum(cited_by>=1), sum(cited_by>=2), sum(cited_by>=5), sum(cited_by>=10), sum(cited_by>=50), "
                   "sum(cited_by>=100), max(cited_by) from node").fetchone()
    S["cited"] = {"texts": r[0], "at_least": [{"n": n, "texts": v} for n, v in zip((1, 2, 5, 10, 50, 100), r[1:7])], "max": r[7]}
    per_art = collections.defaultdict(set)
    for tc, tn, ty, ta, by in L.execute("select target_class, target_number, target_year, target_article, act_id from event "
                                        "where kind in ('amends','completes','repeals','repeals_contrary') and target_article is not null and target_article != ''"):
        per_art[(tc, tn, ty, ta)].add(by.split(":", 1)[1])
    hist = collections.Counter(min(len(v), 5) for v in per_art.values())
    S["articles_changed"] = {"articles": len(per_art), "by_times": [{"times": k, "articles": hist[k]} for k in sorted(hist)],
                             "note": "times = distinct amending texts (FR/AR twins merged); 5 means 5 or more"}
    S["ds"] = data_science()
    S["generated"] = __import__("time").strftime("%Y-%m-%d")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(S, open(OUT, "w"), ensure_ascii=False, indent=1)
    print(json.dumps({k: S[k] for k in ("totals", "decree_series", "findings")}, ensure_ascii=False))
    print(json.dumps({ed: {k: v for k, v in c.items() if k != "per_year"} for ed, c in S["coverage"].items()}, ensure_ascii=False)[:900], {k: v for k, v in S["life"].items() if k != "by_decade"})


if __name__ == "__main__":
    main()
