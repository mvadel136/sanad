"""Mine a French <-> Arabic legal lexicon from the act titles linked between the two editions (acts.sqlite twin table).
Method: each linked act gives a pair (French title, Arabic title); normalised tokens (textnorm); association by Dice coefficient
2*c(f,a) / (c(f)+c(a)) with c(f,a) >= 4 pairs; keep the 3 best partners per word with Dice >= 0.2. Offline, free.
Output: 08-journal-officiel-texte/lexicon-fr-ar.json {"fr2ar": {stem: [[ar, dice], ...]}, "ar2fr": {...}}
Usage: uv run -q --with snowballstemmer python mine_lexicon.py
"""
import collections, json, os, sqlite3, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from textnorm import tokens
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
c = sqlite3.connect(f"file:{os.path.join(D, 'acts.sqlite')}?mode=ro", uri=True)
pairs = c.execute("select a.title, b.title from twin t join act a on a.act_id=t.act_id_fr join act b on b.act_id=t.act_id_ar").fetchall()
cf, ca, cfa = collections.Counter(), collections.Counter(), collections.Counter()
for ft, at in pairs:
    F = {w for w in tokens(ft or "") if len(w) > 2 and not w.isdigit()}; A = {w for w in tokens(at or "") if len(w) > 2 and not w.isdigit()}
    cf.update(F); ca.update(A); cfa.update((f, a) for f in F for a in A)
fr2ar, ar2fr = collections.defaultdict(list), collections.defaultdict(list)
for (f, a), n in cfa.items():
    if n >= 4:
        d = 2 * n / (cf[f] + ca[a])
        if d >= 0.2:
            fr2ar[f].append((a, round(d, 3))); ar2fr[a].append((f, round(d, 3)))
top = lambda m: {k: sorted(v, key=lambda x: -x[1])[:3] for k, v in m.items()}
L = {"pairs": len(pairs), "fr2ar": top(fr2ar), "ar2fr": top(ar2fr)}
json.dump(L, open(os.path.join(D, "lexicon-fr-ar.json"), "w"), ensure_ascii=False, indent=0)
print(len(pairs), "title pairs;", len(L["fr2ar"]), "French words and", len(L["ar2fr"]), "Arabic words with a translation")
for w in ("nomin", "decret", "port", "terrain", "fonctionnair", "retrait", "marches", "minist", "inspect", "budget", "peche", "concess"):
    k = next((x for x in L["fr2ar"] if x.startswith(w)), None)
    if k: print(k, "->", L["fr2ar"][k])
