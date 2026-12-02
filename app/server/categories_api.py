"""Categories and institutions API (27 Nov 2026, plan step C8). Read-only, data from categories.sqlite (server/build_categories.py),
legal_graph.sqlite (acts) and acts.sqlite (sector of each act).
  GET /api/categories                         counts: domains (acts in the domain, acts whose MAIN domain it is, by decade, by type), kinds, types
  GET /api/categories/{domain}/acts           the acts of a domain (filters: type, kind, edition, from, to, main=1, status; offset/limit);
                                             X-Total-Count; every listed act carries its status today
  GET /api/kinds/{kind}/acts                  the acts of one kind across domains (filters: type, domain, edition, status, from, to)
  GET /api/institutions                       ministries (one per sector, with dated names) and public bodies with an acronym (dated names)
  GET /api/institution/{id}                   one institution: dated names + its acts (offset/limit); id = acronym, or "min:<sector>";
                                             for a body also roles {role: n} and each text's role (creation, organisation, appointment,
                                             finance, agreement, dissolution, other)
An act can be in several domains: the domain counts add up to more than the number of acts (said in the answer: "multi": true).
"""
import collections, functools, os, sqlite3, threading

from fastapi import APIRouter, HTTPException, Query, Response

WORK = ("act_id", "edition", "type_class", "number", "number_year", "date", "title", "file", "page", "issue", "twin_act_id")


def make_router(D):
    r = APIRouter()
    tl = threading.local()

    def con():
        c = getattr(tl, "c", None)
        if c is None:
            c = tl.c = sqlite3.connect(f"file:{os.path.join(D, 'categories.sqlite')}?mode=ro", uri=True, check_same_thread=False)
            c.execute("attach database ? as lg", (f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro",))
            c.execute("attach database ? as ax", (f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro",))
        return c

    def status_of(aid):
        r_ = con().execute("select status from act_status where act_id=?", (aid,)).fetchone()
        return r_[0] if r_ else None

    def row(w):
        d = dict(zip(WORK, w))
        return {"act_id": d["act_id"], "edition": d["edition"], "type": d["type_class"], "number": d["number"], "year": d["number_year"],
                "date": d["date"], "title": d["title"], "file": d["file"], "page": d["page"], "issue": d["issue"], "twin": d["twin_act_id"],
                "status": status_of(d["act_id"])}

    def page_of(sql, args, offset, limit, response):
        c = con()
        total = c.execute(f"select count(*) from ({sql})", args).fetchone()[0]
        rows = c.execute(f"select {', '.join('w.' + x for x in WORK)} from lg.work w where w.act_id in ({sql}) "
                         f"order by (w.date is null), w.date desc limit ? offset ?", args + [limit, offset]).fetchall()
        response.headers["X-Total-Count"] = str(total)
        return [row(w) for w in rows]

    @r.get("/api/categories")
    @functools.lru_cache(1)
    def categories():
        c = con()
        doms = []
        for did, ar, fr, en, ref in c.execute("select id, label_ar, label_fr, label_en, reference from domain order by ord"):
            n = c.execute("select count(distinct act_id) from act_domain where domain=?", (did,)).fetchone()[0]
            m = c.execute("select count(*) from act_domain where domain=? and main=1", (did,)).fetchone()[0]
            dec = collections.Counter()
            typ = collections.Counter()
            for d, t in c.execute("select substr(w.date,1,3), w.type_class from act_domain a join lg.work w using(act_id) where a.domain=?", (did,)):
                if d and d.isdigit():
                    dec[d + "0"] += 1
                typ[t] += 1
            sts = dict(c.execute("select s.status, count(*) from act_domain a join act_status s using(act_id) where a.domain=? and a.main=1 "
                                 "group by s.status", (did,)).fetchall())
            doms.append({"id": did, "label": {"ar": ar, "fr": fr, "en": en}, "reference": ref, "acts": n, "main": m,
                         "by_decade": dict(sorted(dec.items())), "by_type": dict(typ.most_common()), "by_status_main": sts})
        kinds = [{"id": k, "label": {"ar": a, "fr": f, "en": e}, "acts": n} for k, a, f, e, n in
                 c.execute("select k.id, k.label_ar, k.label_fr, k.label_en, count(a.act_id) from kind k left join act_kind a on a.kind=k.id "
                           "group by k.id order by 5 desc")]
        types = dict(c.execute("select type_class, count(*) from lg.work group by type_class order by 2 desc").fetchall())
        total = c.execute("select count(*) from lg.work").fetchone()[0]
        with_dom = c.execute("select count(distinct act_id) from act_domain").fetchone()[0]
        multi = c.execute("select count(*) from (select act_id from act_domain group by act_id having count(*) > 1)").fetchone()[0]
        src = dict(c.execute("select source, count(distinct act_id) from act_domain where main=1 group by source").fetchall())
        return {"total_acts": total, "acts_with_domain": with_dom, "acts_in_several_domains": multi, "multi": True, "domain_source": src,
                "domains": doms, "kinds": kinds, "types": types,
                "method": "domains from the AI-written cards' subjects (27,219 cards, Nov 2026) by fixed keyword rules; else from the title; "
                          "else from the issuing ministry. COFOG/EuroVoc-based."}

    @r.get("/api/categories/{domain}/acts")
    def domain_acts(domain: str, response: Response, type: str | None = None, kind: str | None = None, edition: str | None = None,
                    year_from: int | None = Query(None, alias="from", ge=1900, le=2100), year_to: int | None = Query(None, alias="to", ge=1900, le=2100),
                    main: int = 0, status: str | None = None, offset: int = Query(0, ge=0, le=100000), limit: int = Query(30, ge=1, le=100)):
        c = con()
        if not c.execute("select 1 from domain where id=?", (domain,)).fetchone():
            raise HTTPException(404, "unknown domain")
        sql = "select a.act_id from act_domain a join lg.work w using(act_id) where a.domain=?"
        args = [domain]
        if main:
            sql += " and a.main=1"
        if type:
            sql += " and w.type_class=?"; args.append(type)
        if edition in ("ar", "fr"):
            sql += " and w.edition=?"; args.append(edition)
        if kind:
            sql += " and a.act_id in (select act_id from act_kind where kind=?)"; args.append(kind)
        if status:
            sql += " and a.act_id in (select act_id from act_status where status=?)"; args.append(status)
        if year_from:
            sql += " and substr(w.date,1,4) >= ?"; args.append(f"{year_from:04d}")
        if year_to:
            sql += " and substr(w.date,1,4) <= ?"; args.append(f"{year_to:04d}")
        return page_of(sql, args, offset, limit, response)

    @r.get("/api/kinds/{kind}/acts")
    def kind_acts(kind: str, response: Response, type: str | None = None, domain: str | None = None, edition: str | None = None,
                  status: str | None = None, year_from: int | None = Query(None, alias="from", ge=1900, le=2100),
                  year_to: int | None = Query(None, alias="to", ge=1900, le=2100), offset: int = Query(0, ge=0, le=100000),
                  limit: int = Query(30, ge=1, le=100)):
        """The acts of one kind across all domains (individual, organisational, normative, ratification, budget, other)."""
        c = con()
        if not c.execute("select 1 from kind where id=?", (kind,)).fetchone():
            raise HTTPException(404, "unknown kind")
        sql = "select k.act_id from act_kind k join lg.work w using(act_id) where k.kind=?"
        args = [kind]
        if type:
            sql += " and w.type_class=?"; args.append(type)
        if edition in ("ar", "fr"):
            sql += " and w.edition=?"; args.append(edition)
        if domain:
            sql += " and k.act_id in (select act_id from act_domain where domain=? and main=1)"; args.append(domain)
        if status:
            sql += " and k.act_id in (select act_id from act_status where status=?)"; args.append(status)
        if year_from:
            sql += " and substr(w.date,1,4) >= ?"; args.append(f"{year_from:04d}")
        if year_to:
            sql += " and substr(w.date,1,4) <= ?"; args.append(f"{year_to:04d}")
        return page_of(sql, args, offset, limit, response)

    @r.get("/api/institutions")
    @functools.lru_cache(1)
    def institutions():
        c = con()
        mins = collections.defaultdict(list)
        for sec, name, f, l, n in c.execute("select sector, name, first_year, last_year, n from ministry_name order by sector, first_year"):
            mins[sec].append({"name": name, "first": f, "last": l, "n": n})
        nact = dict(c.execute("select sector, count(*) from ax.act where sector is not null group by sector").fetchall())
        import json
        bodies = [{"id": i, "scope": s, "name": n, "names": json.loads(ns), "first": f, "last": l, "acts": k}
                  for i, s, n, ns, f, l, k in c.execute("select id, scope, name, names, first_year, last_year, n_acts from institution order by n_acts desc")]
        return {"ministries": [{"id": "min:" + s, "sector": s, "names": v, "acts": nact.get(s, 0)} for s, v in sorted(mins.items(), key=lambda kv: -nact.get(kv[0], 0))],
                "bodies": bodies,
                "method": "ministries: the names printed above their acts, grouped by sector, with the first and last year of each name; "
                          "bodies: acronyms found with their full name in the titles ('… (SNIM)'); a body's texts are the acts whose title names its acronym."}

    @r.get("/api/institution/{iid:path}")
    def institution(iid: str, response: Response, offset: int = Query(0, ge=0, le=100000), limit: int = Query(30, ge=1, le=100)):
        c = con()
        info = institutions()
        if iid.startswith("min:"):
            m = next((x for x in info["ministries"] if x["id"] == iid), None)
            if not m:
                raise HTTPException(404, "unknown institution")
            acts = page_of("select act_id from ax.act where sector=?", [m["sector"]], offset, limit, response)
            return dict(m, kind="ministry", texts=acts)
        b = next((x for x in info["bodies"] if x["id"] == iid), None)
        if not b:
            raise HTTPException(404, "unknown institution")
        role = dict(c.execute("select act_id, role from act_institution where inst_id=?", (iid,)).fetchall())
        roles = dict(c.execute("select role, count(*) from act_institution where inst_id=? group by role order by 2 desc", (iid,)).fetchall())
        acts = page_of("select act_id from act_institution where inst_id=?", [iid], offset, limit, response)
        for a in acts:
            a["role"] = role.get(a["act_id"], "other")
        return dict(b, kind="body", roles=roles, texts=acts)

    return r
