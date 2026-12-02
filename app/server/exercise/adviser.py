"""LEGAL_ADVISER of the exercise = Sanad itself, queried by the institutional agents (event page: "a Policy and legal adviser agent ...
queried during a simulated error scenarios").
Tools (execute_tool spans in the ledger), all served by the running Sanad app over 127.0.0.1 (SANAD_URL, default http://127.0.0.1:8765):
  search(question, as_of)  /api/ask?texts=1&on=<step date>: hybrid search (words + fine-tuned BGE-M3) and the status of each act ON THE
                           STEP DATE (the status engine is the scenario clock), with the best-matching articles.
  act(act_id, as_of)       /api/act/<id>?on=<date>: one act with all its articles (used when a question names an act).
Publication check added here: the status engine dates a text from its signature; the adviser also compares the step date with the date
of the Journal officiel issue that printed it ("signed but not yet published on that date").
Answer modes: "quote" (no model: the articles themselves, with status lines) or "write" (a model writes <= 6 sentences citing only the
evidence ids; citations and numbers are then checked against the evidence, as in Sanad's chat).
Exports: Adviser(base_url).answer(question, as_of, lang, orchestrator=None, mode="write", key=None) -> dict
"""
import json, os, re, urllib.parse, urllib.request

DIG = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
DEEPEN = int(os.environ.get("SANAD_ADVISER_DEEPEN", "3"))
ACT_ID = re.compile(r"\b(fr|ar):([a-zéèêûôâîç]+):(\d+)-(\d{4})(@\d{4}-\d{2}-\d{2}(?:~\d+)?)?(?![\w@-])", re.I)

SYSTEM = """You are Sanad, the policy and legal adviser of Mauritania's Journal officiel, inside a staged error exercise.
You answer another institution's question using ONLY the evidence items given (articles of the Journal officiel, with their status on the
exercise date). Rules:
- Write at most 6 sentences, in {lang_name}. Cite every legal statement with the evidence id in square brackets, e.g. [fr:loi:20-2017#18].
- Use only ids from the evidence. Never cite a text from memory.
- The law is assessed on the exercise date {date}. If an item is repealed, not yet signed or not yet published on that date, say so.
- Give the signature date and the Journal officiel publication date when they matter.
- If the evidence does not answer the question, say plainly that the corpus found no text on that point (this is a finding, not a failure).
- You advise only: never decide, never order, never sanction."""
LANG = {"fr": "French", "ar": "Arabic", "en": "English"}


def _get(url, timeout=120):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read())


def _status_on(card, as_of):
    if card.get("date") and as_of < card["date"]:
        return "not_yet_signed"
    if card.get("pub_date") and as_of < card["pub_date"]:
        return "not_yet_published"
    return card.get("status") or "unknown"


NUM = re.compile(r"\d{1,3}(?:[ \u00a0\u202f.,\u066b\u066c]\d{3})+(?:[.,]\d+)?|\d+")


def _nums(text):
    """Whole numbers in a text, separators removed (spaces, no-break and narrow spaces, dots, commas, Arabic separators)."""
    return {re.sub(r"[ \u00a0\u202f.,\u066b\u066c]", "", m) for m in NUM.findall(str(text or "").translate(DIG))}


def _status_line(it):
    s = {"not_yet_signed": "not yet signed", "not_yet_published": "signed, NOT YET PUBLISHED in the Journal officiel",
         "repeal_not_yet_published": "in force: its repeal was signed but NOT YET PUBLISHED on this date",
         "presumed_in_force": "presumed in force", "repealed": "REPEALED", "amended": "in force, amended"}.get(it["status_on_date"], it["status_on_date"])
    ev = ("; " + "; ".join(it["evidence"][:2])) if it.get("evidence") and it["status_on_date"] not in ("presumed_in_force",) else ""
    return f"on {it['as_of']}: {s}; signed {it.get('date') or '?'}, published in JO n° {it.get('issue') or '?'} of {it.get('pub_date') or '?'}{ev}"


def _ws(t):
    return re.sub(r"\s+", " ", t or "").strip()


NAMED_CUE = re.compile(r"notamment|en particulier|à savoir|in particular|especially|لا\s*سيما|خاصة|وخصوصا", re.I)
PARTIAL = re.compile(r"(?:modifi|compl[ée]t|abrog|rempla[cç])\w*(?:\s*(?:,|et|ou)\s*(?:modifi|compl[ée]t|abrog|rempla[cç])\w*)*\s+certain(?:e)?s\s+"
                     r"(?:de\s+ses\s+)?(?:dispositions|articles)|(?:يعدل|يكمل|يلغي|يحل\s+محل)(?:\s*(?:و|أو)\s*(?:يعدل|يكمل|يلغي|يحل\s+محل))*\s+بعض\s+"
                     r"(?:مقتضيات|أحكام|مواد|المواد|الأحكام)", re.I)


def named_in_repeal(act_id, evidence):
    """True when a "contrary provisions repealed" evidence quote names this act (number and year) right after "notamment"."""
    m = re.match(r"^(?:fr|ar):[^:]+:(\d+)-(\d{4})", str(act_id or ""))
    if not m:
        return False
    n, y = m.group(1).lstrip("0") or "0", m.group(2)
    pat = re.compile(rf"(?<![\d.])0*{n}\s*[-/–]\s*{y}(?!\d)|(?<!\d){y}\s*[-/–]\s*0*{n}(?![\d])" + (rf"|(?<!\d){y[2:]}\s*\.\s*0*{n}(?!\d)" if y < "2000" else ""))
    for e in evidence or []:
        e = str(e).translate(DIG)
        if "contrary provisions repealed" not in e:
            continue
        for c in NAMED_CUE.finditer(e):
            if pat.search(e[c.end():c.end() + 60]):
                return True
    return False


def drop_other_types(question, items):
    """1 Dec (B4 round 4, grader r3): asked about « l'arrêté n° 84-2018 », the adviser returned décret 84-2018 (retirement of magistrates,
    signed 29 Mar 2018) first, and three agents took its date for the arrêté's. When the question names an act WITH its type, evidence of
    another type with the same number and year is a different act: dropped, when evidence of the named type is there."""
    try:
        from .engine import act_refs
    except ImportError:
        return items
    want = {}
    for typ, num, year in act_refs(question):
        want.setdefault((num, year), set()).add(typ)
    if not want:
        return items
    key = lambda it: (str(it.get("number") or "").lstrip("0") or "0", str(it.get("year") or ""))
    have = {key(it) for it in items if key(it) in want and it.get("type") in want[key(it)]}
    return [it for it in items if not (key(it) in have and it.get("type") not in want[key(it)])]


class Adviser:
    def __init__(self, base_url=None, max_items=10, max_chars=700):
        self.base = (base_url or os.environ.get("SANAD_URL", "http://127.0.0.1:8765")).rstrip("/")
        self.max_items, self.max_chars = max_items, max_chars
        self.full = int(os.environ.get("SANAD_FULL_CHARS", "4000"))
        self._cards, self._ranks = {}, {}

    def card(self, aid, as_of):
        """One act with all its articles on a date (/api/act), cached for the run (the absence check reads the same acts many times)."""
        k = (aid, as_of)
        if k not in self._cards:
            self._cards[k] = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}?on={as_of}")
        return self._cards[k]

    def rank(self, aid, as_of, q):
        """Article numbers of one act ranked for a query by meaning (fine-tuned BGE-M3, cross-language) and words (/api/act?q=), cached."""
        k = (aid, as_of, q[:480])
        if k not in self._ranks:
            c = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}?" + urllib.parse.urlencode({"on": as_of, "q": q[:480]}))
            self._ranks[k] = [str(r["no"]) for r in c.get("q_rank") or []]
            self._cards.setdefault((aid, as_of), c)
        return self._ranks[k]

    def item(self, c, aid, x, as_of, rid=None):
        """Evidence item for article x of act card c, with its WHOLE text and its status on the date."""
        base = {k: c.get(k) for k in ("act_id", "type", "number", "year", "date", "pub_date", "issue", "file", "page", "twin", "status")}
        base.update(act_id=aid, title=(c.get("title") or "")[:200], evidence=c.get("evidence") or [], as_of=as_of)
        base["status_on_date"] = self._effective(base, as_of)
        return {**base, "id": rid or f"{aid}#{x.get('no')}", "article": x.get("no"), "page": x.get("page") or c.get("page"),
                "text": _ws(x.get("text"))[:self.full]}

    def _meta(self, aid):
        """Publication date and title of an act, cached; {} if unknown."""
        if not hasattr(self, "_metac"):
            self._metac = {}
        if aid not in self._metac:
            try:
                c = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}", 60)
                self._metac[aid] = {"pub_date": c.get("pub_date"), "title": c.get("title") or ""}
            except Exception:
                self._metac[aid] = {}
        return self._metac[aid]

    def _pub(self, aid):
        """Publication date of an act (issue date), cached; None if unknown."""
        return self._meta(aid).get("pub_date")

    def _effective(self, item, as_of):
        """Review 27 Nov: the status engine dates a repeal by the repealing act's SIGNATURE. A repeal whose every repealing act was not yet
        published on the date is not effective yet: report 'repeal_not_yet_published' (the text is still the one in force)."""
        st = _status_on(item, as_of)
        if st in ("repealed", "amended", "partly_repealed_contrary_provisions"):
            ids = {m.group(0) for e in item.get("evidence") or [] for m in ACT_ID.finditer(str(e))}
            pubs = [self._pub(i) for i in ids]
            if ids and all(p and p > as_of for p in pubs):
                return "repeal_not_yet_published" if st != "amended" else "presumed_in_force"
        if st == "partly_repealed_contrary_provisions" and named_in_repeal(item.get("act_id"), item.get("evidence")):
            return "repealed"
        if st == "repealed":
            src = {m.group(0) for e in item.get("evidence") or [] if str(e).startswith("repeals by") for m in ACT_ID.finditer(str(e))}
            if src and all(PARTIAL.search(self._meta(i).get("title") or "") for i in src):
                return "amended"
        return st

    def search(self, question, as_of, lang=None):
        q = urllib.parse.urlencode({"q": question[:480], "on": as_of, "texts": "true", **({"ui": lang} if lang else {})})
        r = _get(f"{self.base}/api/ask?{q}")
        items = []
        named = {m.group(0).lower() for m in ACT_ID.finditer(question)}
        for c in r.get("acts", [])[:5]:
            base = {"act_id": c["act_id"], "title": (c.get("title") or "")[:200], "type": c.get("type"), "number": c.get("number"),
                    "year": c.get("year"), "date": c.get("date"), "pub_date": c.get("pub_date"), "issue": c.get("issue"),
                    "file": c.get("file"), "page": c.get("page"), "twin": c.get("twin"), "status": c.get("status"),
                    "evidence": c.get("evidence") or [], "as_of": as_of}
            base["status_on_date"] = self._effective(base, as_of)
            arts = c.get("articles") or []
            if not arts:
                items.append({**base, "id": c["act_id"], "article": None, "text": base["title"]})
            for a in arts[:3]:
                items.append({**base, "id": f"{c['act_id']}#{a['no']}", "article": a["no"], "page": a.get("page") or c.get("page"),
                              "text": re.sub(r"\s+", " ", a.get("text") or "")[:self.max_chars]})
        for aid in named:
            if not any(it["act_id"].lower() == aid for it in items):
                items += self.act(aid, as_of, question)[:3]
        items = drop_other_types(question, items)
        items = self._deepen(question, as_of, items)
        seen = {}
        for it in items:
            k = seen[it["id"]] = seen.get(it["id"], 0) + 1
            if k > 1:
                it["id"] = f"{it['id']}~{k}"
        return items[:self.max_items + DEEPEN]

    def _deepen(self, question, as_of, items):
        """27 Nov (scenario 3, Arabic): the search finds the right law but returns its definitions (art. 1-3) rather than the articles that
        answer (transfers abroad, processor, direct marketing). The FOCUS act (its number is written in the question, else the act with the
        most articles found) gets up to DEEPEN more of its own articles, ranked by meaning inside the act (/api/act?q=), placed after
        its first articles. Measured by the scenario checks (E2) before adoption."""
        if not DEEPEN or not items:
            return items
        nums = set(re.findall(r"\d+", question.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))))
        acts = list(dict.fromkeys(it["act_id"] for it in items))
        named = [a for a in acts if (m := re.search(r":(\d+)-(\d{4})(?:@[\d~-]+)?$", a)) and m.group(2) in nums and
                 ({m.group(1), m.group(1).zfill(3)} & nums)]
        count = {a: sum(1 for it in items if it["act_id"] == a) for a in acts}
        focus = named[0] if named else max(acts, key=lambda a: count[a])
        if not named and count[focus] < 2:
            return items
        try:
            c = _get(f"{self.base}/api/act/{urllib.parse.quote(focus, safe=':')}?" + urllib.parse.urlencode({"on": as_of, "q": question[:480]}))
        except Exception:
            return items
        have = {str(it.get("article")) for it in items if it["act_id"] == focus}
        by_no = {str(a.get("no")): a for a in c.get("articles") or []}
        add = [by_no[str(r["no"])] for r in c.get("q_rank") or [] if str(r["no"]) not in have and str(r["no"]) in by_no][:DEEPEN]
        if not add:
            return items
        base = {k: c.get(k) for k in ("act_id", "type", "number", "year", "date", "pub_date", "issue", "file", "page", "twin", "status")}
        base.update(title=(c.get("title") or "")[:200], evidence=c.get("evidence") or [], as_of=as_of)
        base["status_on_date"] = self._effective(base, as_of)
        new = [{**base, "id": f"{focus}#{a['no']}", "article": a["no"], "page": a.get("page") or c.get("page"), "deepened": True,
                "text": re.sub(r"\s+", " ", a.get("text") or "")[:self.max_chars]} for a in add]
        last = max(i for i, it in enumerate(items) if it["act_id"] == focus)
        return items[:last + 1] + new + items[last + 1:]

    def act(self, aid, as_of, question=""):
        try:
            c = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}?on={as_of}")
        except Exception:
            return []
        base = {k: c.get(k) for k in ("act_id", "type", "number", "year", "date", "pub_date", "issue", "file", "page", "twin", "status")}
        base.update(title=(c.get("title") or "")[:200], evidence=c.get("evidence") or [], as_of=as_of)
        base["status_on_date"] = self._effective(base, as_of)
        qt = set(re.findall(r"\w{4,}", question.lower()))
        arts = sorted(c.get("articles") or [], key=lambda a: -len(qt & set(re.findall(r"\w{4,}", (a.get("text") or "").lower()))))
        return [{**base, "id": f"{aid}#{a['no']}", "article": a["no"], "page": a.get("page"),
                 "text": re.sub(r"\s+", " ", a.get("text") or "")[:self.max_chars]} for a in arts[:5]]

    def status(self, act_id, as_of, date=None, pub_date=None):
        """Status of one act on another date (evidence received at an earlier step is re-checked on the current step's date)."""
        k = (act_id, as_of)
        if not hasattr(self, "_st"):
            self._st = {}
        if k not in self._st:
            try:
                r = _get(f"{self.base}/api/status/{urllib.parse.quote(act_id, safe=':')}?on={as_of}", 30)
                self._st[k] = self._effective({"act_id": act_id, "date": date, "pub_date": pub_date, "status": r.get("status"),
                                               "evidence": r.get("evidence")}, as_of)
            except Exception:
                self._st[k] = _status_on({"date": date, "pub_date": pub_date, "status": "unknown"}, as_of)
        return self._st[k]

    def mandate(self, basis, as_of, role=""):
        """An institution's founding texts as evidence on a date (grader 27 Nov: agents said "no power" when their own law gives it).
        basis: ids from institutions.yaml ("fr:loi:20-2017#64" = that article; "fr:décret:13-2022" = its 3 articles closest to the role).
        30 Nov (B4 round 3): every article WHOLE (up to SANAD_FULL_CHARS; it was cut to 700 here and 350 in the engine), and a whole-act
        entry ranked BY MEANING (/api/act?q=role): ranking an English role against an Arabic act by shared words picked arts. 1-3
        (definitions) of ar:loi:44-2010 and ar:décret:180-2011. Articles listed explicitly for the same act are not repeated."""
        listed = {}
        for b in basis:
            aid, _, no = b.partition("#")
            if no:
                listed.setdefault(aid, set()).add(no.partition("~")[0])
        out = []
        for b in basis:
            aid, _, no = b.partition("#")
            no, _, dup = no.partition("~")
            try:
                c = self.card(aid, as_of)
            except Exception:
                c = None
            if c is not None:
                arts = c.get("articles") or []
                if no:
                    same = [x for x in arts if str(x.get("no")) == no]
                    if same:
                        pick = [same[int(dup) - 1]] if dup.isdigit() and int(dup) <= len(same) else same
                        it = self.item(c, aid, pick[0], as_of, rid=b)
                        it["text"] = " [...] ".join(_ws(x.get("text")) for x in pick)[:self.full * len(pick)]
                        out.append(it)
                        continue
                else:
                    try:
                        order = self.rank(aid, as_of, role) if role.strip() else []
                    except Exception:
                        order = []
                    by_no = {}
                    for x in arts:
                        by_no.setdefault(str(x.get("no")), x)
                    nos = [n for n in order if n in by_no and n not in listed.get(aid, set())][:3]
                    if nos:
                        out += [self.item(c, aid, by_no[n], as_of) for n in nos]
                        continue
            out += self._mandate_old(b, as_of, role)
        return out

    def _mandate_old(self, b, as_of, role=""):
        """The pre-30-Nov lookup, kept as the fallback (act not served whole, or no meaning ranking)."""
        out = []
        for b in [b]:
            aid, _, no = b.partition("#")
            no, _, dup = no.partition("~")
            if no:
                try:
                    c = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}?on={as_of}")
                    same = [x for x in c.get("articles") or [] if str(x.get("no")) == no]
                    if same:
                        pick = [same[int(dup) - 1]] if dup.isdigit() and int(dup) <= len(same) else same
                        base_ = {k: c.get(k) for k in ("act_id", "type", "number", "year", "date", "pub_date", "issue", "file", "page", "twin", "status")}
                        base_.update(title=(c.get("title") or "")[:200], evidence=c.get("evidence") or [], as_of=as_of)
                        base_["status_on_date"] = self._effective(base_, as_of)
                        txt = " [...] ".join(re.sub(r"\s+", " ", x.get("text") or "") for x in pick)[:self.max_chars * len(pick)]
                        out.append({**base_, "id": b, "article": no, "page": pick[0].get("page"), "text": txt})
                        continue
                except Exception:
                    pass
            items = self.act(aid, as_of, role)
            if no:
                items = [it for it in items if str(it.get("article")) == no] or \
                        [it for it in self.act(aid, as_of, f"article {no} " + role) if str(it.get("article")) == no]
                if not items:
                    try:
                        c = _get(f"{self.base}/api/act/{urllib.parse.quote(aid, safe=':')}?on={as_of}")
                        a = next((x for x in c.get("articles") or [] if str(x.get("no")) == no), None)
                        if a:
                            base = {k: c.get(k) for k in ("act_id", "type", "number", "year", "date", "pub_date", "issue", "file", "page", "twin", "status")}
                            base.update(title=(c.get("title") or "")[:200], evidence=c.get("evidence") or [], as_of=as_of)
                            base["status_on_date"] = self._effective(base, as_of)
                            items = [{**base, "id": f"{aid}#{no}", "article": a["no"], "page": a.get("page"),
                                      "text": re.sub(r"\s+", " ", a.get("text") or "")[:self.max_chars]}]
                    except Exception:
                        items = []
            else:
                items = items[:3]
            out += items
        return out

    def answer(self, question, as_of, lang="fr", orchestrator=None, mode="write", key=None):
        items = self.search(question, as_of, lang)
        ev = {it["id"]: it for it in items}
        block = "\n".join(f"[EVIDENCE {it['id']}] {it['type']} {it['number']}-{it['year']} «{it['title'][:120]}» ({_status_line(it)})\n{it['text']}"
                          for it in items)
        out = {"question": question, "as_of": as_of, "evidence": items, "silent": not items, "mode": mode}
        if mode == "quote" or orchestrator is None or not items:
            out["answer"] = ("No text of the corpus answers this question." if not items else
                             "\n".join(f"[{it['id']}] ({_status_line(it)}): {it['text'][:300]}" for it in items[:5]))
            out.update(option="none (quotes)", model=None, cited=[it["id"] for it in items[:5]], unverified_numbers=[], invalid_cites=[])
            return out
        sysm = SYSTEM.format(lang_name=LANG.get(lang, "French"), date=as_of)
        user = f"[TASK:adviser]\nExercise date: {as_of}\nQuestion: {question}\n\nEvidence:\n{block}\n\nAnswer now."
        r = orchestrator.complete(sysm, user, 700, key=key)
        text = r["text"].strip()
        cited = list(dict.fromkeys(re.findall(r"\[((?:fr|ar):[^\]\s]+)\]", text)))
        invalid = [c for c in cited if c not in ev]
        pool = _nums(block + " " + question)
        unver = sorted(n for n in _nums(text) if len(n) >= 2 and n not in pool and not re.fullmatch(r"(19|20)\d\d", n))
        try:
            import currency
            conv = set(currency.converted_numbers(text, unver, block))
            out["converted_numbers"] = [n for n in unver if n in conv]
            unver = [n for n in unver if n not in conv]
        except ImportError:
            pass
        out.update(answer=text, cited=cited, invalid_cites=invalid, unverified_numbers=unver, option=r["option"], model=r["model"],
                   usage={k: r.get(k) for k in ("in", "out", "cost_usd", "latency_s")}, why=r.get("why"), prompt=user, system=sysm)
        return out
