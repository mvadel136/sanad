"""The whole law network for Explore > Network (web/viz/netFull.js): one dot for every text in graph.sqlite.
Output: web/data/network-full.json (what the first draw needs) and web/data/network-titles.json (titles, loaded when needed).

Layout, fixed seeds, same output for the same database:
- texts with at least one resolved link: the largest family (connected component) in the centre, laid out with Kamada-Kawai
  (igraph, C code, about 25 s); the other families laid out the same way, scaled to the same link length and packed around it,
  biggest first, closest to the centre;
- texts with no resolved link: an outer ring whose angle is the year (first year of the archive at the top, clockwise), one bar
  per year. A bar is as thick as the number of texts in it, so a busy year makes a thicker band; inside a bar the texts are
  stacked by type (laws inside, then decrees, orders, decisions, other) and spread with a golden-ratio sequence plus a stable hash.
  Texts whose year was not read sit in their own block in the gap at the top.
Every count the page shows is written into the file ("counts"); nothing is typed in the interface.

Why not networkx forceatlas2_layout: measured 1.35 s per iteration on the 3,887-text family (about 7 min for 300 iterations);
igraph's Kamada-Kawai takes about 25 s and gives a round, evenly filled disc that sits well inside the time ring.

Usage (from sanad-app/):
  env -u VIRTUAL_ENV PATH=$HOME/.local/bin:/usr/bin:/bin uv run --isolated --no-project -q --with igraph --with numpy python server/build_network.py
The databases are opened read-only; nothing is written next to them.
"""
import collections, json, math, os, random, re, sqlite3, sys, time, zlib

import igraph as ig
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from titles import clean_title

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "web", "data", "network-full.json")
OUT_T = os.path.join(ROOT, "web", "data", "network-titles.json")

SEED = 7
WORLD = 10000
R_WORLD = 4800
TYPES = ["loi", "ordonnance", "décret", "arrêté", "décision", "délibération", "circulaire"]
CLASSES = ["law", "decree", "order", "decision", "other"]
CLASS_OF = {"loi": 0, "ordonnance": 0, "décret": 1, "arrêté": 2, "décision": 3}
KINDS = ["refers", "cites", "amends", "completes", "repeals", "repeals_contrary"]
EDGE_CLASS = {"refers": "reference", "cites": "reference", "amends": "change", "completes": "change", "repeals": "repeal", "repeals_contrary": "repeal"}
TITLE_MAX = 160


def db(name):
    return sqlite3.connect(f"file:{os.path.join(D, name)}?mode=ro", uri=True)


def h01(s, salt=""):
    """Stable hash of a string in [0, 1) (crc32: the same on every run and machine, unlike hash())."""
    return zlib.crc32((salt + s).encode("utf-8")) / 2**32


def year_span():
    """First and last year of the archive, as build_stats.py reads them (Gazette page years)."""
    try:
        G = db("gazette.sqlite")
        y0, y1 = G.execute("select min(year), max(year) from page where year glob '[12][0-9][0-9][0-9]'").fetchone()
        G.close()
        return int(y0), int(y1)
    except sqlite3.Error:
        return None


def kk(g, rng):
    """Kamada-Kawai from a seeded random start (igraph would otherwise draw its own start)."""
    n = g.vcount()
    if n == 1:
        return [(0.0, 0.0)]
    if n == 2:
        a = rng.random() * math.pi
        return [(-0.5 * math.cos(a), -0.5 * math.sin(a)), (0.5 * math.cos(a), 0.5 * math.sin(a))]
    seed = [[rng.uniform(-1, 1) * math.sqrt(n), rng.uniform(-1, 1) * math.sqrt(n)] for _ in range(n)]
    return [tuple(p) for p in g.layout_kamada_kawai(seed=seed, maxiter=50 * n).coords]


def median_edge(coords, edges):
    L = sorted(math.dist(coords[a], coords[b]) for a, b in edges)
    return L[len(L) // 2] if L else 1.0


def main():
    t0 = time.time()
    GR = db("graph.sqlite")
    GR.execute("begin")
    rows = GR.execute("select node_id, type_class, number, number_year, title from node").fetchall()
    erows = GR.execute("select kind, src, dst from edge where resolved=1 and src != dst").fetchall()
    GR.rollback(); GR.close()
    span = year_span()
    years_ok = [int(r[3]) for r in rows if re.fullmatch(r"[12]\d{3}", str(r[3] or ""))]
    Y0, Y1 = span or (min(years_ok), max(years_ok))

    def year(ny):
        return int(ny) if re.fullmatch(r"[12]\d{3}", str(ny or "")) and Y0 <= int(ny) <= Y1 else None

    types = TYPES + sorted({r[1] for r in rows} - set(TYPES))
    tix = {t: i for i, t in enumerate(types)}
    numkey = lambda s: (0, int(s), s) if str(s).isdigit() else (1, 0, str(s))
    rows.sort(key=lambda r: (year(r[3]) or 9999, tix[r[1]], r[0].split(":", 1)[0], numkey(r[2]), r[0]))
    ids = [r[0] for r in rows]
    ix = {k: i for i, k in enumerate(ids)}
    n = len(ids)
    for nid, tc, num, ny, _ in rows:
        assert nid.split("@", 1)[0] == f"{nid.split(':', 1)[0]}:{tc}:{num}-{ny}", nid

    kinds_ix = {k: i for i, k in enumerate(KINDS)}
    edges = sorted({(ix[s], ix[d], kinds_ix[k]) for k, s, d in erows if k in kinds_ix}, key=lambda e: (e[2], e[0], e[1]))
    assert len(edges) == len(erows), "a link kind is missing from KINDS"
    deg = [0] * n
    for a, b, _ in edges:
        deg[a] += 1; deg[b] += 1
    pairs = sorted({(min(a, b), max(a, b)) for a, b, _ in edges})
    linked = sorted({i for p in pairs for i in p})
    g = ig.Graph(n=n, edges=pairs)
    comps = sorted((sorted(c) for c in g.connected_components() if len(c) > 1), key=lambda c: (-len(c), c[0]))
    giant, small = comps[0], comps[1:]
    print(f"{n} texts, {len(edges)} links, {len(linked)} linked, {len(comps)} families (largest {len(giant)})", flush=True)

    rng = random.Random(SEED)
    X = [0.0] * n; Y = [0.0] * n

    sub = g.subgraph(giant)
    lay = kk(sub, rng)
    cx = sum(p[0] for p in lay) / len(lay); cy = sum(p[1] for p in lay) / len(lay)
    lay = [(x - cx, y - cy) for x, y in lay]
    rr = sorted(math.hypot(*p) for p in lay)
    r99 = rr[int(0.99 * (len(rr) - 1))]
    RG = 1000.0
    k = RG / r99
    for v, (x, y) in zip(giant, lay):
        x, y = x * k, y * k
        r = math.hypot(x, y)
        if r > RG * 1.06:
            f = RG * (1.06 + 0.04 * math.tanh((r / RG - 1.06) / 0.04)) / r
            x, y = x * f, y * f
        X[v], Y[v] = x, y
    core_r = max(math.hypot(X[v], Y[v]) for v in giant)
    s_core = median_edge({v: (X[v], Y[v]) for v in giant}, [(giant[a], giant[b]) for a, b in sub.get_edgelist()])
    gap = math.sqrt(math.pi * core_r ** 2 / len(giant))
    print(f"core laid out ({time.time() - t0:.0f} s), median link {s_core:.1f}, spacing {gap:.1f}", flush=True)

    lays, rcs = [], []
    for comp in small:
        sg = g.subgraph(comp)
        lay = kk(sg, rng)
        me = median_edge(lay, sg.get_edgelist()) or 1.0
        L = gap * 0.95
        lay = [(x / me * L, y / me * L) for x, y in lay]
        mx = sum(p[0] for p in lay) / len(lay); my = sum(p[1] for p in lay) / len(lay)
        lay = [(x - mx, y - my) for x, y in lay]
        lays.append(lay); rcs.append(max(math.hypot(*p) for p in lay) + gap * 0.35)
    GOLD = math.pi * (3 - math.sqrt(5))
    m = len(small)
    Rc = np.array(rcs)
    P = np.zeros((m, 2))
    used = math.pi * (core_r + gap * 2) ** 2
    for i in range(m):
        used += math.pi * Rc[i] ** 2 / 0.62
        r = math.sqrt(used / math.pi) - Rc[i]
        a = i * GOLD
        P[i] = (r * math.sin(a), -r * math.cos(a))
    pad = gap * 0.25
    for _ in range(120):
        d = P[:, None, :] - P[None, :, :]
        dist = np.sqrt((d ** 2).sum(-1)) + np.eye(m)
        over = (Rc[:, None] + Rc[None, :] + pad) - dist
        np.fill_diagonal(over, 0)
        over = np.clip(over, 0, None)
        if over.max() < 0.5:
            break
        P += 0.5 * (d / dist[..., None] * over[..., None]).sum(1)
        rad = np.sqrt((P ** 2).sum(1))
        lo = core_r + gap * 1.5 + Rc
        f = np.where(rad < lo, lo / np.maximum(rad, 1e-6), 1.0)
        P *= f[:, None]
    placed = [(float(P[i, 0]), float(P[i, 1]), float(Rc[i])) for i in range(m)]
    for i, comp in enumerate(small):
        for v, (lx, ly) in zip(comp, lays[i]):
            X[v], Y[v] = P[i, 0] + lx, P[i, 1] + ly
    circles = float((Rc ** 2).sum())
    band_r = max([core_r] + [math.hypot(x, y) + r for x, y, r in placed])
    print(f"{len(small)} small families packed ({time.time() - t0:.0f} s): core {core_r:.0f}, band {band_r:.0f}, "
          f"circles fill {circles / (band_r ** 2 - core_r ** 2):.2f} of the band", flush=True)

    iso = [i for i in range(n) if not deg[i]]
    yr = [year(r[3]) for r in rows]
    by_year = collections.defaultdict(list)
    for i in iso:
        by_year[yr[i]].append(i)
    nyears = Y1 - Y0 + 1
    no_year = by_year.get(None, [])
    max_year = max(len(by_year.get(y, [])) for y in range(Y0, Y1 + 1))
    mean_year = sum(len(by_year.get(y, [])) for y in range(Y0, Y1 + 1)) / nyears
    ny_w = max(2, math.ceil(len(no_year) / mean_year))
    slots = nyears + 1 + ny_w + 1
    da = 2 * math.pi / slots
    a_first = (1 + ny_w / 2 + 0.5) * da
    R1 = band_r + gap * 3
    TMAX = R1 * 0.5

    def fill(members, a_start, width, thick):
        """Spread `members` over the annular sector [a_start, a_start+width] x [R1, R1+thick], stacked by type from the inside."""
        m = sorted(members, key=lambda i: (CLASS_OF.get(rows[i][1], 4), tix[rows[i][1]], h01(ids[i])))
        cnt = len(m)
        r_in2, r_out2 = R1 * R1, (R1 + thick) ** 2
        for kk_, i in enumerate(m):
            u = (kk_ + 0.5) / cnt
            v = ((kk_ + 1) * 0.6180339887498949 + h01(ids[i], "v") * 0.35) % 1.0
            u = min(0.999, max(0.001, u + (h01(ids[i], "u") - 0.5) * 1.6 / cnt))
            r = math.sqrt(r_in2 + u * (r_out2 - r_in2))
            a = a_start + width * (0.07 + 0.86 * v)
            X[i], Y[i] = r * math.sin(a), -r * math.cos(a)

    thick = {}
    for y in range(Y0, Y1 + 1):
        m = by_year.get(y, [])
        if m:
            thick[y] = TMAX * len(m) / max_year
            fill(m, a_first + (y - Y0) * da, da, thick[y])
    if no_year:
        ny_thick = TMAX * len(no_year) / (max_year * ny_w)
        fill(no_year, -ny_w * da / 2, ny_w * da, ny_thick)
    else:
        ny_thick = 0

    R_out = R1 + TMAX
    sc = R_WORLD / R_out
    C = WORLD / 2
    q = lambda v: int(round(C + v * sc))
    xs = [q(v) for v in X]; ys = [q(v) for v in Y]
    assert all(0 <= v <= WORLD for v in xs + ys)

    by_kind = collections.Counter(KINDS[e[2]] for e in edges)
    by_eclass = collections.Counter(EDGE_CLASS[KINDS[e[2]]] for e in edges)
    by_class = collections.Counter(CLASSES[CLASS_OF.get(r[1], 4)] for r in rows)
    by_class_linked = collections.Counter(CLASSES[CLASS_OF.get(rows[i][1], 4)] for i in linked)
    runs = []
    for y in yr:
        if runs and runs[-1][0] == y:
            runs[-1][1] += 1
        else:
            runs.append([y, 1])
    counts = {
        "texts": n, "linked": len(linked), "isolated": len(iso), "links": len(edges), "pairs": len(pairs),
        "families": len(comps), "largestFamily": len(giant), "noYear": sum(1 for y in yr if y is None), "noYearIsolated": len(no_year),
        "byKind": {k: by_kind[k] for k in KINDS}, "byEdgeClass": {k: by_eclass[k] for k in ("change", "repeal", "reference")},
        "byClass": {c: by_class[c] for c in CLASSES}, "byClassLinked": {c: by_class_linked[c] for c in CLASSES},
        "maxLinks": max(deg),
    }
    nums = [int(r[2]) if re.fullmatch(r"[1-9]\d*", str(r[2])) else str(r[2]) for r in rows]
    yx = [[i, int(r[3])] for i, r in enumerate(rows) if r[3] is not None and yr[i] is None]
    yrun = [y for y, c in runs for _ in range(c)]
    yxd = dict(yx)
    sfx = []
    for i, r in enumerate(rows):
        y_ = yxd.get(i, yrun[i])
        plain = f"{'ar' if ids[i].startswith('ar:') else 'fr'}:{types[tix[r[1]]]}:{nums[i]}-{'None' if y_ is None else y_}"
        assert ids[i].split("@", 1)[0] == plain, ids[i]
        if ids[i] != plain:
            sfx.append([i, ids[i][len(plain):]])
    out = {
        "v": 1, "generated": time.strftime("%Y-%m-%d"), "source": "graph.sqlite (resolved links, src != dst)",
        "n": n, "world": WORLD,
        "types": types, "typeClass": [CLASS_OF.get(t, 4) for t in types], "classes": CLASSES,
        "kinds": KINDS, "kindClass": [["change", "repeal", "reference"].index(EDGE_CLASS[k]) for k in KINDS], "edgeClasses": ["change", "repeal", "reference"],
        "years": runs,
        "t": "".join(str(tix[r[1]]) for r in rows) if len(types) <= 10 else None,
        "ed": "".join("1" if i.startswith("ar:") else "0" for i in ids),
        "no": nums, "yx": yx, "sfx": sfx,
        "x": xs, "y": ys,
        "ea": [e[0] for e in edges], "eb": [e[1] for e in edges], "ek": "".join(str(e[2]) for e in edges),
        "ring": {"y0": Y0, "y1": Y1, "a0": round(a_first, 6), "da": round(da, 6), "r1": round(R1 * sc, 1), "tmax": round(TMAX * sc, 1),
                 "gap": {"a": round(-ny_w * da / 2, 6), "w": round(ny_w * da, 6), "t": round(ny_thick * sc, 1)},
                 "thick": [round(thick.get(y, 0) * sc, 1) for y in range(Y0, Y1 + 1)],
                 "isolated": [len(by_year.get(y, [])) for y in range(Y0, Y1 + 1)]},
        "core": {"r": round(core_r * sc, 1), "band": round(band_r * sc, 1)},
        "counts": counts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    def cut(t):
        t = re.sub(r"\s+", " ", clean_title(t) or "").strip()
        return t if len(t) <= TITLE_MAX else t[:TITLE_MAX].rsplit(" ", 1)[0].rstrip(" ,;:-–") + " …"
    key = zlib.crc32("\n".join(ids).encode("utf-8"))
    out["key"] = key
    open(OUT, "w", encoding="utf-8").write(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    titles = {"v": 1, "n": n, "key": key, "titles": [cut(r[4]) for r in rows]}
    open(OUT_T, "w", encoding="utf-8").write(json.dumps(titles, ensure_ascii=False, separators=(",", ":")))
    print(json.dumps(counts, ensure_ascii=False))
    print(f"{OUT}: {os.path.getsize(OUT):,} B; {OUT_T}: {os.path.getsize(OUT_T):,} B; {time.time() - t0:.0f} s")


if __name__ == "__main__":
    main()
