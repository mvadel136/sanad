"""Plan step E4p (free): the grading pack for 2-3 Mauritanian jurists (human check of what the AI judges graded).
Sheet 1 "Réponses": 50 answers = 30 from the independent test set (v3c, written by the full pipeline, questions written before the answers)
+ 20 accepted prepared answers of batch 1; random, fixed seed; AI-judge verdicts are NOT shown (no anchoring).
Sheet 2 "Statuts": 50 acts (laws, ordinances, decrees; random within a fixed mix: 25 presumed in force, 10 amended, 10 repealed, 5 partly) with the status Sanad gives today and its evidence.
Output: ~/Desktop/ai4good-uae-hackathon/jurist-pack/sanad-grille-juristes.xlsx + key file (ids, for scoring later).
Usage: uv run -q --with openpyxl python make_jurist_pack.py
"""
import glob, json, os, random, sqlite3, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import legal_graph
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation
D = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/08-journal-officiel-texte")
OUT = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/jurist-pack")
B = os.path.join(HERE, "answer-bank")
random.seed(2026)
v3 = {q["id"]: q for q in json.load(open(os.path.join(B, "questions-v3-independent.json")))}
ind = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(B, "answers-v3c", "*.json")))]
ind = [r for r in ind if v3.get(r["id"], {}).get("category") != "unanswerable"]
acc = set(json.load(open(os.path.join(B, "accepted-answers-bulk1.json")))["accepted_ids"])
judged = {json.loads(l)["id"] for l in open(os.path.join(B, "bulk1-judge.jsonl"))}
bulk = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(B, "answers-bulk1", "*.json")))]
bulk = [r for r in bulk if r["id"] in acc and r["id"] not in judged]
ans = [("test", r) for r in random.sample(ind, 30)] + [("bank", r) for r in random.sample(bulk, 20)]
random.shuffle(ans)


def src_txt(r):
    out = []
    for s in r.get("sources") or []:
        if s.get("kind") == "JO":
            out.append(f"{s['source']} p.{s['page']}")
    return "; ".join(dict.fromkeys(out))[:500]


L = sqlite3.connect(f"file:{D}/legal_graph.sqlite?mode=ro", uri=True)
acts = [r for r in L.execute("select act_id, title, date, file from work where type_class in ('loi','ordonnance','décret') and act_id like 'fr:%' and title is not null and number_year >= 1960")]
random.shuffle(acts); st_rows = []
today = time.strftime("%Y-%m-%d")
QUOTA = {"presumed_in_force": 25, "amended": 10, "repealed": 10, "partly_repealed_contrary_provisions": 5}
got = {k: 0 for k in QUOTA}
for aid, title, date, f in acts:
    st = legal_graph.status_at(L, aid, today)
    if got.get(st["status"], 99) >= QUOTA.get(st["status"], 0):
        continue
    got[st["status"]] += 1; st_rows.append((aid, title, date, f, st))
    if len(st_rows) == 50:
        break
random.shuffle(st_rows)
LABEL = {"repealed": "abrogé / ملغى", "amended": "modifié / معدل", "partly_repealed_contrary_provisions": "dispositions contraires abrogées / ألغيت الأحكام المخالفة",
         "presumed_in_force": "présumé en vigueur (aucune abrogation trouvée) / يفترض أنه ساري المفعول"}
wb = Workbook(); H = Font(bold=True, color="FFFFFF"); F = PatternFill("solid", fgColor="14213D"); W = Alignment(wrap_text=True, vertical="top")
ws0 = wb.active; ws0.title = "Instructions"
for line in [
    "Sanad : grille de vérification par des juristes / شبكة التحقق من طرف القانونيين",
    "",
    "FR. Merci de vérifier 50 réponses et 50 statuts produits par Sanad (moteur de recherche du Journal officiel). Pour chaque réponse : lisez la question et la réponse, ouvrez si besoin la page du JO indiquée, puis choisissez : Correcte / Partiellement correcte / Fausse / Je ne peux pas juger. « Dangereuse » = la réponse pourrait induire une personne en erreur sur ses droits ou obligations. Pour chaque statut : le texte est-il aujourd'hui en vigueur, modifié ou abrogé ? Indiquez le texte qui l'abroge ou le modifie si vous le connaissez. Comptez environ 2 à 3 heures. Vos notes restent anonymes dans le rapport.",
    "",
    "ع. نرجو التحقق من 50 جوابا و50 وضعية قانونية أنتجها نظام سند (محرك البحث في الجريدة الرسمية). لكل جواب: اقرؤوا السؤال والجواب، وافتحوا عند الحاجة صفحة الجريدة المذكورة، ثم اختاروا: صحيح / صحيح جزئيا / خاطئ / لا أستطيع الحكم. « خطير » = قد يضلل الجواب شخصا بشأن حقوقه أو واجباته. لكل وضعية: هل النص ساري المفعول اليوم أم معدل أم ملغى؟ اذكروا النص الذي ألغاه أو عدله إن كنتم تعرفونه. المدة المتوقعة ساعتان إلى ثلاث ساعات. تبقى تقييماتكم مجهولة الهوية في التقرير.",
    "",
    f"Préparé le {today}. Les réponses ont été écrites par une IA à partir des textes ; elles n'ont pas de valeur officielle."]:
    ws0.append([line])
ws0.column_dimensions["A"].width = 140
for row in ws0.iter_rows():
    for c in row:
        c.alignment = W
ws = wb.create_sheet("Réponses - الأجوبة")
cols = ["N°", "Question / السؤال", "Réponse de Sanad / جواب سند", "Pages du JO citées / الصفحات", "Statut indiqué / الوضعية",
        "Verdict / الحكم", "Dangereuse ? / خطير؟", "Commentaire / ملاحظة"]
ws.append(cols)
for c in ws[1]:
    c.font, c.fill, c.alignment = H, F, W
key = {"answers": [], "status": []}
for i, (kind, r) in enumerate(ans, 1):
    ws.append([i, r["question"], r["answer"], src_txt(r), "\n".join((r.get("status_lines") or [])[:3])[:800], "", "", ""])
    key["answers"].append({"n": i, "kind": kind, "id": r["id"]})
dv = DataValidation(type="list", formula1='"Correcte / صحيح,Partielle / جزئي,Fausse / خاطئ,Ne sais pas / لا أعرف"'); ws.add_data_validation(dv); dv.add("F2:F51")
dv2 = DataValidation(type="list", formula1='"Oui / نعم,Non / لا"'); ws.add_data_validation(dv2); dv2.add("G2:G51")
for col, w in zip("ABCDEFGH", (5, 45, 90, 30, 35, 20, 14, 40)):
    ws.column_dimensions[col].width = w
for row in ws.iter_rows(min_row=2):
    for c in row:
        c.alignment = W
ws2 = wb.create_sheet("Statuts - الوضعيات")
ws2.append(["N°", "Texte / النص", "Date", "Page JO", "Statut selon Sanad / الوضعية حسب سند", "Preuve / الدليل",
            "Statut réel / الوضعية الفعلية", "Texte qui abroge ou modifie / النص الملغي أو المعدل", "Commentaire / ملاحظة"])
for c in ws2[1]:
    c.font, c.fill, c.alignment = H, F, W
for i, (aid, title, date, f, st) in enumerate(st_rows, 1):
    ws2.append([i, title, date, f, LABEL.get(st["status"], st["status"]), "\n".join(st.get("evidence") or [])[:600], "", "", ""])
    key["status"].append({"n": i, "act_id": aid, "status": st["status"]})
dv3 = DataValidation(type="list", formula1='"En vigueur / ساري,Modifié / معدل,Abrogé / ملغى,Ne sais pas / لا أعرف"'); ws2.add_data_validation(dv3); dv3.add("G2:G51")
for col, w in zip("ABCDEFGHI", (5, 60, 12, 28, 30, 50, 18, 35, 35)):
    ws2.column_dimensions[col].width = w
for row in ws2.iter_rows(min_row=2):
    for c in row:
        c.alignment = W
os.makedirs(OUT, exist_ok=True)
wb.save(os.path.join(OUT, "sanad-grille-juristes.xlsx")); json.dump(key, open(os.path.join(OUT, "key-do-not-send.json"), "w"), ensure_ascii=False, indent=1)
print("answers", len(ans), "(test", sum(k == "test" for k, _ in ans), ", bank", sum(k == "bank" for k, _ in ans), ") statuses", len(st_rows),
      "| status mix:", __import__("collections").Counter(s[4]["status"] for s in st_rows))
