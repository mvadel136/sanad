"""Categories of the texts (27 Nov 2026, plan step C8). Free, no AI call: it uses the AI-written cards already made (27,219 cards, subjects
written by Claude Sonnet 5.5 in Nov 2026) and fixed rules. Output: 08-journal-officiel-texte/categories.sqlite (read-only for the app).

1. Subject domains: 15 domains modelled on the UN Classification of the Functions of Government (COFOG) and EuroVoc's domains, adapted to
   what the Journal officiel contains. A card's free subjects ("fonction publique", "permis de recherche", "ratification" …; 7,864 distinct)
   are mapped to domains by the keyword rules below (normalised, accents removed). An act gets EVERY domain its subjects point to (several
   groups per act) and one MAIN domain (the most frequent among its subjects; ties: the order below). Metadata subjects ("journal officiel",
   "sommaire") and place names are ignored. Acts without a card take the domain of their sector (the ministry that issued them).
   Twins (the other edition of the same act) get the same domains.
2. Kind (from the card): individual measure, organisational, rule (normative), ratification, budget, other.
3. Institutions: see build_institutions() (ministries grouped across renamings by sector, public bodies by acronym, dated names).
Usage: uv run -q python server/build_categories.py [out.sqlite]
"""
import ast, collections, json, os, re, sqlite3, sys, unicodedata

D = os.environ.get("SANAD_DATA") or os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")

DOMAINS = [
    ("public_service", "الوظيفة العمومية والعمل", "Fonction publique et travail", "Civil service and labour", "COFOG 01.3 / EuroVoc 04",
     ["fonction publique", "nomination", "carriere", "retraite", "recrutement", "concours", "titularisation", "remuneration", "discipline",
      "disponibilite", "demission", "indemnit", "travail", "emploi", "personnel", "statut particulier", "avancement", "detachement", "salaire",
      "conge", "formation professionnelle", "cessation", "radiation", "licenciement", "syndica", "deces", "affectation", "integration",
      "sanction disciplinaire", "revocation", "interim", "stage", "mise a la retraite", "admission a la retraite"]),
    ("defence_security", "الدفاع والأمن", "Défense et sécurité", "Defence and security", "COFOG 02-03 / EuroVoc 08",
     ["defense", "armee", "garde nationale", "police", "gendarmerie", "militaire", "securite", "protection civile", "terroris", "surete", "ordre public", "homme de troupe", "sous-officier", "gardes nationaux",
      "forces armees", "garde presidentielle", "douanes militaires", "officier"]),
    ("justice", "العدالة والحقوق", "Justice et droits", "Justice and rights", "COFOG 03.3 / EuroVoc 12",
     ["justice", "magistra", "tribunal", "juridiction", "cour supreme", "penal", "procedure", "droits de l'homme", "avocat", "notaire",
      "huissier", "prison", "penitentiaire", "esclavage", "corruption", "statut personnel", "nationalite", "naturalisation", "grace", "amnistie",
      "cour des comptes"]),
    ("public_finance", "المالية العامة والضرائب", "Finances publiques et fiscalité", "Public finance and tax", "COFOG 01.1 / EuroVoc 24",
     ["finances publiques", "budget", "fiscal", "impot", "taxe", "douane", "loi de finances", "marches publics", "tresor", "comptab",
      "redevance", "subvention", "dette", "avance", "credit budgetaire", "depense", "recettes", "patrimoine de l'etat", "privatisation",
      "finances", "enregistrement", "emprunt"]),
    ("economy_business", "الاقتصاد والتجارة والمقاولات", "Économie, commerce et entreprises", "Economy, trade and business", "COFOG 04.1 / EuroVoc 20",
     ["commerce", "investissement", "industrie", "artisanat", "entreprise", "societe", "banque", "assurance", "concurrence", "prix",
      "economie", "zone franche", "change", "monnaie", "microfinance", "consommat", "metrologie", "normalisation", "tourisme", "plan",
      "importation", "exportation"]),
    ("mining_energy", "المعادن والنفط والطاقة", "Mines, pétrole et énergie", "Mining, oil and energy", "COFOG 04.3-04.4 / EuroVoc 66",
     ["mines", "minier", "permis de recherche", "permis d'exploitation", "or", "hydrocarbure", "petrol", "gaz", "energie", "electricit",
      "carriere industrielle", "minerai de fer", "fer", "cuivre", "quartz", "substances", "snim", "uranium", "diamant", "phosphate", "gypse"]),
    ("agriculture_environment", "الزراعة والصيد والبيئة", "Agriculture, pêche et environnement", "Agriculture, fisheries and environment",
     "COFOG 04.2, 05 / EuroVoc 52, 56", ["agricult", "peche", "elevage", "developpement rural", "cooperative", "environnement", "eau",
      "hydraulique", "foret", "desertification", "parc national", "faune", "flore", "veterinaire", "semence", "irrigation", "peche maritime",
      "ressources halieutiques", "pastoral", "climat", "gomme arabique"]),
    ("land_urban", "العقار والعمران وأملاك الدولة", "Foncier, urbanisme et domaines", "Land, urban planning and state property",
     "COFOG 06.1 / EuroVoc 28", ["foncier", "domaine public", "domaine", "urbanisme", "terrain", "concession", "lotissement", "habitat",
      "cadastre", "propriete", "expropriation", "logement", "construction", "occupation temporaire", "autorisation d'occupation",
      "utilite publique"]),
    ("health_social", "الصحة والشؤون الاجتماعية", "Santé et affaires sociales", "Health and social affairs", "COFOG 07, 10 / EuroVoc 28",
     ["sante", "medic", "hopital", "pharmac", "affaires sociales", "securite sociale", "protection sociale", "handicap", "famille", "femme",
      "enfan", "solidarite", "assurance maladie", "action sociale", "pension", "caisse nationale", "pauvrete"]),
    ("education_research", "التعليم والتكوين والبحث", "Éducation, formation et recherche", "Education, training and research",
     "COFOG 09 / EuroVoc 32", ["enseignement", "education", "ecole", "universit", "formation", "recherche scientifique", "bourse", "baccalaureat",
      "lycee", "college", "etudiant", "diplome", "alphabetisation", "mahadra"]),
    ("transport_infrastructure", "النقل والتجهيز والاتصالات", "Transports, équipement et télécommunications",
     "Transport, infrastructure and telecommunications", "COFOG 04.5 / EuroVoc 48", ["transport", "aviation", "aeroport", "port", "route",
      "telecommunication", "poste", "equipement", "travaux publics", "chemin de fer", "maritime", "navigation", "numerique", "internet",
      "circulation routiere", "batiment", "marine marchande"]),
    ("foreign_cooperation", "العلاقات الخارجية والاتفاقيات", "Relations extérieures et accords", "Foreign relations and agreements",
     "COFOG 01.2 / EuroVoc 08", ["ratification", "accord", "convention", "pret", "financement", "cooperation", "affaires etrangeres",
      "diplomat", "ambassad", "consul", "traite", "protocole", "garantie", "don", "bailleur", "contribution internationale"]),
    ("culture_religion_media", "الثقافة والشؤون الإسلامية والإعلام", "Culture, religion et médias", "Culture, religion and media",
     "COFOG 08 / EuroVoc 28", ["culture", "affaires islamiques", "islam", "mosquee", "communication", "presse", "audiovisuel", "information",
      "sport", "jeunesse", "patrimoine", "musee", "livre", "radio", "television", "waqf", "pelerinage", "zakat"]),
    ("political_institutions", "المؤسسات الدستورية والانتخابات", "Institutions et élections", "Constitutional institutions and elections",
     "COFOG 01.1 / EuroVoc 04", ["election", "electoral", "parti", "parlement", "assemblee nationale", "senat", "constitution", "referendum",
      "conseil constitutionnel", "president de la republique", "presidence de la republique", "gouvernement", "premier ministre", "ceni",
      "mediateur", "delegation de signature", "merite national", "decoration", "distinction honorifique", "ordre national"]),
    ("territorial_admin", "الإدارة الإقليمية واللامركزية", "Administration territoriale et décentralisation", "Territorial administration",
     "COFOG 01.3 / EuroVoc 04", ["decentralisation", "commune", "wilaya", "moughataa", "region", "collectivites", "administration territoriale",
      "etat civil", "organisation administrative", "circonscription", "arrondissement", "interieur", "finances locales",
      "organisation territoriale"]),
]
IGNORE = re.compile(r"^(journal officiel|sommaire( du journal officiel)?|table des matieres|nouakchott|nouadhibou|mauritanie|avis|annonces?|divers|actes divers|"
                    r"administration|rectificatif|trarza|tiris zemmour|brakna|gorgol|assaba|adrar|inchiri|tagant|guidimakha|hodh el gharbi|hodh ech chargui|dakhlet nouadhibou)$")
SECTOR_DOMAIN = {
    "Fonction publique / travail": "public_service", "Intérieur / décentralisation": "territorial_admin", "Défense": "defence_security",
    "Économie / plan / commerce": "economy_business", "Éducation / enseignement / recherche": "education_research",
    "Présidence / Premier ministère / Gouvernement": "political_institutions", "Finances / budget": "public_finance", "Justice": "justice",
    "Mines / pétrole / énergie / industrie": "mining_energy", "Culture / communication / affaires islamiques": "culture_religion_media",
    "Santé / affaires sociales": "health_social", "Affaires étrangères": "foreign_cooperation", "Équipement / transports": "transport_infrastructure",
    "Pêche / mer": "agriculture_environment", "Développement rural / environnement": "agriculture_environment",
    "Hydraulique / énergie": "mining_energy", "Habitat / urbanisme": "land_urban",
}
KIND = {"individual": ("إجراء فردي", "Mesure individuelle", "Individual measure"), "organisational": ("تنظيم مؤسسة", "Organisation", "Organisational"),
        "organisationnel": None, "normative": ("قاعدة عامة", "Règle générale", "General rule"), "ratification": ("مصادقة", "Ratification", "Ratification"),
        "budget": ("ميزانية", "Budget", "Budget"), "other": ("أخرى", "Autre", "Other")}



def live_articles(con):
    if con.execute("select 1 from main.sqlite_master where name='article_superseded'").fetchone():
        con.execute("create temp view if not exists article as select rowid as rowid, act_id, art_no, label, page, text from main.article "
                    "where rowid not in (select rowid from main.article_superseded)")
    return con

def norm(s):
    s = unicodedata.normalize("NFKD", str(s).lower().replace("’", "'").replace("`", "'"))
    return re.sub(r"\s+", " ", "".join(ch for ch in s if not unicodedata.combining(ch))).strip(" .'\"")


def namekey(s):
    return re.sub(r"[^a-z0-9]+", " ", norm(s)).strip()


def merge_variants(cnt):
    """Name variants -> {best spelling: count}: OCR spellings within 0.9 similarity of a more frequent one are merged into it; a one-off
    variant is dropped when a variant seen 3 times or more exists (SNIM: 'Industriclie', 'ct Minière', and a different company)."""
    import difflib
    out = collections.Counter()
    for n, c in cnt.most_common():
        k = namekey(n)
        tgt = next((b for b in out if difflib.SequenceMatcher(None, namekey(b), k).ratio() >= 0.9), None)
        out[tgt or n] += c
    if out and out.most_common(1)[0][1] >= 3:
        out = collections.Counter({n: c for n, c in out.items() if c >= 2})
    return out


def subjects_of(raw):
    try:
        L = json.loads(raw)
    except Exception:
        try:
            L = ast.literal_eval(raw)
        except Exception:
            L = []
    return [norm(x) for x in L if str(x).strip()]


WHOLE = {"or", "eau", "gaz", "don", "fer", "port", "pret", "plan", "prix", "traite", "ordre national"}


def _match(k, subj):
    k = k.strip()
    if k in WHOLE:
        return re.search(rf"\b{re.escape(k)}s?\b", subj) is not None
    if len(k) <= 4:
        return re.search(rf"\b{re.escape(k)}", subj) is not None
    return k in subj


def domains_of(subj):
    return [did for did, *_, kws in DOMAINS if any(_match(k, subj) for k in kws)]


HEAD = (r"(?:Soci[ée]t[ée]|Office|Agence|Caisse|Banque|Centre|Commission|Conseil|Autorit[ée]|[EÉ]tablissement|[EÉ]cole|Institut|Haute|Fonds|"
        r"Compagnie|Port|Universit[ée]|Direction|Programme|Projet|Union|Organisation|Association|Comit[ée]|Observatoire|Cellule|F[ée]d[ée]ration|"
        r"D[ée]l[ée]gation|Inspection|Bureau|Laboratoire|Zone|Chambre|Corps|Agence|R[ée]gie|Imprimerie|Mus[ée]e|Biblioth[eè]que|Radio|T[ée]l[ée]vision|"
        r"Garde|Brigade|Tribunal|Cour|Parquet|Minist[eè]re|Secr[ée]tariat|Commissariat|Mutuelle|Coop[ée]rative)")
PAIR = re.compile(r"(" + HEAD + r"\b[^()\n]{2,120}?)\s*\(\s*([A-Z][A-Z0-9&]{1,9})\s*\)")
ACR_STOP = {"RIM", "PR", "PM", "MJ", "UM", "MRO", "MRU", "SA", "SARL", "SAS", "BP", "TTC", "HT", "CFA", "FCFA", "USD", "EUR", "DTS", "NB", "CF",
            "EPA", "EPIC", "SEM", "SN", "ONG", "TIRIS", "ZEMMOUR", "ADRAR", "TAGANT", "BRAKNA", "TRARZA", "GORGOL", "ASSABA", "INCHIRI",
            "NOUAKCHOTT", "NOUADHIBOU", "HODH", "GUIDIMAKHA", "AKJOUJT", "ATAR", "KIFFA", "ROSSO", "KAEDI", "ZOUERATE", "II", "III", "IV", "VI", "VII", "VIII", "IX", "XI", "XII", "ET", "DU", "DE", "LA", "LE", "NO", "BO", "JO", "TVA", "BIC", "CA", "MW", "KV"}
INTERNATIONAL = {"BID", "IDA", "FAD", "BAD", "FADES", "FSD", "OFID", "AFD", "BEI", "FKDEA", "FMI", "BIRD", "UNICEF", "PNUD", "FAO", "OMS",
                 "UNESCO", "PAM", "UE", "CEDEAO", "UMA", "OMVS", "OCI", "BADEA", "FIDA", "OPEP", "BOAD", "FEM", "KFAED", "SFD", "ADFD", "CEE", "FED",
                 "BM", "OIT", "OMC", "ONU", "UA", "OUA", "LEA", "ISESCO", "ALECSO", "AIEA", "OACI", "OMI", "UIT", "UPU", "OMM", "OMPI"}


INTL_NAME = {"BID": "Banque islamique de développement", "IDA": "Association internationale de développement", "FAD": "Fonds africain de développement",
             "BAD": "Banque africaine de développement", "FADES": "Fonds arabe pour le développement économique et social",
             "FSD": "Fonds saoudien pour le développement", "OFID": "Fonds de l'OPEP pour le développement international",
             "AFD": "Agence française de développement", "BEI": "Banque européenne d'investissement",
             "FKDEA": "Fonds koweïtien pour le développement économique arabe", "FMI": "Fonds monétaire international",
             "BIRD": "Banque internationale pour la reconstruction et le développement", "UNICEF": "Fonds des Nations unies pour l'enfance",
             "PNUD": "Programme des Nations unies pour le développement", "FAO": "Organisation des Nations unies pour l'alimentation et l'agriculture",
             "OMS": "Organisation mondiale de la santé", "UNESCO": "Organisation des Nations unies pour l'éducation, la science et la culture",
             "PAM": "Programme alimentaire mondial", "UE": "Union européenne", "CEDEAO": "Communauté économique des États de l'Afrique de l'Ouest",
             "UMA": "Union du Maghreb arabe", "OMVS": "Organisation pour la mise en valeur du fleuve Sénégal", "OCI": "Organisation de la coopération islamique",
             "BADEA": "Banque arabe pour le développement économique en Afrique", "FIDA": "Fonds international de développement agricole",
             "OPEP": "Organisation des pays exportateurs de pétrole", "FEM": "Fonds pour l'environnement mondial", "CEE": "Communauté économique européenne",
             "FED": "Fonds européen de développement", "OIT": "Organisation internationale du travail", "OMC": "Organisation mondiale du commerce",
             "ONU": "Organisation des Nations unies", "UA": "Union africaine", "OUA": "Organisation de l'unité africaine",
             "AIEA": "Agence internationale de l'énergie atomique", "OACI": "Organisation de l'aviation civile internationale",
             "OMI": "Organisation maritime internationale", "UIT": "Union internationale des télécommunications"}


def clean_issuer(s):
    s = re.split(r"\s*(?::|\.\s|\bActes?\b|\bACTES?\b|\best charg|\bsont charg|\bet le wali|\bD[ée]cret\b|\bArr[êe]t[ée]\b|\bArticle\b|"
                 r"\bARTICLE\b|\b[àa] compter\b|\bune r[ée]gie\b|\bet les\b|\d|_|…|\.\.|\||\bcontre\b|,\s*greffier)", s or "")[0]
    s = re.sub(r"\s+", " ", s).strip(" .,;:-")
    return s if s.lower().startswith(("minist", "pr\u00e9sidence", "presidence", "premier", "secr\u00e9tariat", "secretariat")) and 8 <= len(s) <= 140 else None


ROLES = [("creation", r"\bcr[ée]ation\b|\bcr[ée]ant\b|\binstituant\b|إنشاء|ينشئ"),
         ("organisation", r"organisation|fonctionnement|statuts?\b|attributions|r[ée]organis|تنظيم|سير"),
         ("appointment", r"nomination|nommant|d[ée]signation|\bnomm[ée]|تعيين|يعين"),
         ("finance", r"subvention|budget|pr[êe]t|financement|cr[ée]dit|emprunt|garantie|capital|redevance|تمويل|قرض|ميزانية"),
         ("agreement", r"ratification|accord|convention|protocole|avenant|approbation|مصادقة|اتفاقية"),
         ("dissolution", r"dissolution|suppression|liquidation|abrogeant|حل\b|إلغاء")]


def role_of(t):
    """What a text does to the institution it names, from the title's verb (first match in this order; else 'other')."""
    t = (t or "").lower()
    return next((r for r, rx in ROLES if re.search(rx, t)), "other")


def build_institutions(o, L, G, twin, title, year_of):
    names = collections.defaultdict(lambda: collections.defaultdict(list))
    for sec, iss, d in G.execute("select sector, issuer, date from node where issuer is not null and sector is not null"):
        nm = clean_issuer(iss)
        if nm:
            names[sec][namekey(nm)].append((nm, (d or "")[:4]))
    o.execute("create table ministry_name(sector, name, first_year, last_year, n int)")
    rows = []
    import difflib
    for sec, by in names.items():
        groups = []
        for k, L_ in sorted(by.items(), key=lambda kv: -len(kv[1])):
            g = next((g for g in groups if difflib.SequenceMatcher(None, g[1], k).ratio() >= 0.9), None)
            if g:
                g[2] += [y for _, y in L_]
            else:
                groups.append([collections.Counter(n for n, _ in L_).most_common(1)[0][0], k, [y for _, y in L_]])
        for nm, k, yl in groups:
            ys = sorted(y for y in yl if y.isdigit())
            if len(yl) < 5 or not ys:
                continue
            rows.append((sec, nm, ys[0], ys[-1], len(yl)))
    o.executemany("insert into ministry_name values (?,?,?,?,?)", rows)
    full = collections.defaultdict(collections.Counter)
    for aid, t in title.items():
        if not aid.startswith("fr:") or not t:
            continue
        t1 = re.sub(r"-\s+", "", t)
        for m in PAIR.finditer(t1):
            acr = m.group(2)
            if acr in ACR_STOP or len(acr) < 2:
                continue
            nm = re.sub(r"\s+", " ", m.group(1)).strip(" ,;:")
            heads = list(re.finditer(HEAD + r"\b", nm))
            if len(heads) > 1:
                nm = nm[heads[-1].start():]
            full[acr][nm] += 1
    insts, links = [], []
    alias = {}
    by_name = collections.defaultdict(list)
    for acr, nms in full.items():
        by_name[norm(nms.most_common(1)[0][0])].append(acr)
    for nm_, acrs in by_name.items():
        if len(acrs) > 1 and len(nm_) >= 15:
            keep = max(acrs, key=lambda a: sum(full[a].values()))
            for a in acrs:
                if a != keep:
                    alias[a] = keep; full[keep].update(full[a])
    for acr in list(alias):
        full.pop(acr, None)
    rev = collections.defaultdict(list)
    for a, k in alias.items():
        rev[k].append(a)
    for acr, nms in full.items():
        rx = re.compile(r"(?<![A-Za-z0-9])(?:" + "|".join(re.escape(a) for a in [acr] + rev.get(acr, [])) + r")(?![A-Za-z0-9])")
        hit = set()
        for aid, t in title.items():
            if not aid.startswith("fr:") or not t:
                continue
            t1 = re.sub(r"-\s+", "", t)
            if rx.search(t1):
                hit.add(aid)
                if twin.get(aid):
                    hit.add(twin[aid])
        if len(hit) < 3:
            continue
        ys = sorted(y for y in (year_of.get(a) for a in hit) if y)
        nms = merge_variants(nms)
        dated = []
        for n, c in nms.most_common(6):
            ny = sorted(y for y in (year_of.get(a) for a in hit if a.startswith("fr:") and norm(n) in norm(re.sub(r"-\s+", "", title.get(a) or ""))) if y)
            dated.append({"name": n, "first": ny[0] if ny else None, "last": ny[-1] if ny else None, "n": c})
        for a_ in rev.get(acr, []):
            dated.append({"name": a_, "alias": True})
        insts.append((acr, "international" if acr in INTERNATIONAL else "national", INTL_NAME.get(acr) or nms.most_common(1)[0][0],
                      json.dumps(dated, ensure_ascii=False),
                      ys[0] if ys else None, ys[-1] if ys else None, len(hit)))
        links += [(a, acr, role_of(title.get(a) if a.startswith("fr:") else title.get(twin.get(a)) or title.get(a))) for a in hit]
    o.execute("create table institution(id primary key, scope, name, names, first_year, last_year, n_acts int)")
    o.executemany("insert into institution values (?,?,?,?,?,?,?)", insts)
    o.execute("create table act_institution(act_id, inst_id, role)")
    o.executemany("insert into act_institution values (?,?,?)", links)
    o.execute("create index ai_i on act_institution(inst_id)"); o.execute("create index ai_a on act_institution(act_id)")
    print(f"ministries: {len(names)} sectors, {len(rows)} dated names; bodies with an acronym: {len(insts)} "
          f"({sum(1 for i in insts if i[1]=='national')} national, {sum(1 for i in insts if i[1]=='international')} international), {len(links)} act links")
    print("largest bodies:", [(i[0], i[2][:40], i[6]) for i in sorted(insts, key=lambda x: -x[6])[:15]])


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(D, "categories.sqlite")
    L = live_articles(sqlite3.connect(f"file:{os.path.join(D, 'legal_graph.sqlite')}?mode=ro", uri=True))
    C = sqlite3.connect(f"file:{os.path.join(D, 'cards.sqlite')}?mode=ro", uri=True)
    G = sqlite3.connect(f"file:{os.path.join(D, 'graph.sqlite')}?mode=ro", uri=True)
    A = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
    twin = dict(L.execute("select act_id, twin_act_id from work"))
    acts = [r[0] for r in L.execute("select act_id from work")]
    sector = dict(A.execute("select act_id, sector from act where sector is not null"))
    order = {d[0]: i for i, d in enumerate(DOMAINS)}; order["public_service"] = len(DOMAINS)
    dom, kind, smap, stats = {}, {}, collections.Counter(), collections.Counter()
    subj_dom = {}
    in_index = set(acts)
    for aid, raw, k in C.execute("select act_id, subjects, kind from card"):
        if aid not in in_index:
            continue
        cnt = collections.Counter()
        for s in subjects_of(raw):
            if IGNORE.match(s):
                continue
            if s not in subj_dom:
                subj_dom[s] = domains_of(s)
            for d in subj_dom[s]:
                cnt[d] += 1
            smap[s] += 1
        k = "organisational" if k == "organisationnel" else k
        for a in (aid, twin.get(aid)):
            if not a:
                continue
            if cnt:
                main_d = sorted(cnt, key=lambda d: (-cnt[d], order[d]))[0]
                dom[a] = (main_d, sorted(cnt), "card")
            if k in KIND:
                kind[a] = k
    title = dict(L.execute("select act_id, title from work"))
    for a in acts:
        if a in dom:
            continue
        t = norm(title.get(a) or "") if a.startswith("fr:") else norm(title.get(twin.get(a)) or "")
        hits = collections.Counter({did: sum(_match(k, t) for k in kws) for did, *_, kws in DOMAINS})
        hits = +hits
        if hits:
            main_d = sorted(hits, key=lambda d: (-hits[d], order[d]))[0]
            dom[a] = (main_d, sorted(hits), "title")
            continue
        sd = SECTOR_DOMAIN.get(sector.get(a) or sector.get(twin.get(a)) or "")
        if sd:
            dom[a] = (sd, [sd], "sector")
    if os.path.exists(out):
        os.replace(out, out + ".prev")
    o = sqlite3.connect(out)
    o.execute("create table domain(id primary key, label_ar, label_fr, label_en, reference, ord int)")
    o.executemany("insert into domain values (?,?,?,?,?,?)", [(d[0], d[1], d[2], d[3], d[4], i) for i, d in enumerate(DOMAINS)])
    o.execute("create table act_domain(act_id, domain, main int, source)")
    o.executemany("insert into act_domain values (?,?,?,?)", [(a, d, int(d == m), src) for a, (m, ds, src) in dom.items() for d in ds])
    o.execute("create index ad_d on act_domain(domain)"); o.execute("create index ad_a on act_domain(act_id)")
    o.execute("create table kind(id primary key, label_ar, label_fr, label_en)")
    o.executemany("insert into kind values (?,?,?,?)", [(k, *v) for k, v in KIND.items() if v])
    o.execute("create table act_kind(act_id primary key, kind)")
    o.executemany("insert into act_kind values (?,?)", list(kind.items()))
    o.execute("create table subject_map(subject, n int, domains)")
    o.executemany("insert into subject_map values (?,?,?)", [(s, n, ",".join(subj_dom.get(s, []))) for s, n in smap.most_common()])
    sys.path.insert(0, os.environ.get("SANAD_PIPE") or os.path.expanduser("~/Desktop/ai4good-uae-hackathon/aws-sandbox-2026-11/ocr-test-2026-11-21"))
    import time as _t
    import legal_graph
    today = _t.strftime("%Y-%m-%d")
    o.execute("create table act_status(act_id primary key, status, on_date)")
    o.executemany("insert into act_status values (?,?,?)", [(a, legal_graph.status_at(L, a, today)["status"], today) for a in acts])
    o.execute("create index ast_s on act_status(status)")
    print("statuses today:", dict(o.execute("select status, count(*) from act_status group by status order by 2 desc").fetchall()))
    year_of = {a: (d or "")[:4] for a, d in L.execute("select act_id, date from work") if d and str(d)[:4].isdigit()}
    build_institutions(o, L, G, twin, title, year_of)
    if L.execute("select 1 from sqlite_master where name='df1_constitution'").fetchone():
        for (a,) in L.execute("select act_id from df1_constitution where role != 'original'").fetchall():
            o.execute("delete from act_domain where act_id=?", (a,))
            o.execute("insert into act_domain values (?,?,?,?)", (a, "political_institutions", 1, "df1"))
            o.execute("insert or ignore into act_kind values (?,?)", (a, "normative"))
            dom[a] = ("political_institutions", ["political_institutions"], "df1")
    o.commit()
    n_any = len(dom); n_card = sum(1 for v in dom.values() if v[2] == "card")
    multi = sum(1 for v in dom.values() if len(v[1]) > 1)
    unmapped = sum(n for s, n in smap.items() if not subj_dom.get(s))
    src_n = collections.Counter(v[2] for v in dom.values())
    print(f"acts {len(acts)}: with a domain {n_any} ({100*n_any/len(acts):.1f}%; by source {dict(src_n)}); "
          f"in several domains {multi}; subject uses not mapped {unmapped} of {sum(smap.values())}")
    print("by main domain:", collections.Counter(v[0] for v in dom.values()).most_common())
    print("kinds:", collections.Counter(kind.values()).most_common())
    print("top unmapped subjects:", [(s, n) for s, n in smap.most_common() if not subj_dom.get(s)][:40])
    print("written", out)


if __name__ == "__main__":
    main()
