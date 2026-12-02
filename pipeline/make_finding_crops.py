"""Proof images for the findings (27 Nov 2026, owner: "I look at each page and see no difference"): for every finding confirmed by three
readings (findings/recheck-3.jsonl, CONFIRMED_3), the printed LINE of each edition is cut out of the page image and the number that
differs is boxed, so a reader sees the difference at once instead of searching a whole page.
How the line is found (no AI): the page is rendered at 200 dpi; Tesseract (English model: the Gazette prints Latin digits in both
editions) gives every word's box; the words whose digits equal one of the finding's numbers are the anchors; the crop is the anchor's
column, from 2 lines above to 2 lines below. No anchor found = no crop (the site keeps the page link). Nothing is written in the data.
Output: sanad-app/web/data/finding-crops/<id>-<ed>.webp + index.json {key: {ed: {file, page, img, values, boxes}}}
Usage: python3 -I make_finding_crops.py [--limit N]
"""
import hashlib, io, json, os, re, subprocess, sys, glob
from concurrent.futures import ThreadPoolExecutor

from PIL import Image, ImageDraw

F = os.path.expanduser("~/Desktop/ige-detachement/projet-E-agent-juridique/04-analyse/findings")
CORPUS = os.path.expanduser("~/Desktop/aiokay/data")
OUT = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/submission/sanad-app/web/data/finding-crops")
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def pdf_path(fn):
    hits = glob.glob(os.path.join(CORPUS, "**", fn), recursive=True)
    return hits[0] if hits else None


def render(pdf, page):
    raw = subprocess.run(["pdftoppm", "-r", "200", "-gray", "-png", "-f", str(page), "-l", str(page), pdf], capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(raw)).convert("L")


def words(im):
    b = io.BytesIO(); im.save(b, format="PNG")
    tsv = subprocess.run(["nice", "-n", "15", "tesseract", "stdin", "stdout", "-l", "eng", "--psm", "3", "tsv"], input=b.getvalue(),
                         capture_output=True).stdout.decode("utf-8", "replace")
    out = []
    for line in tsv.splitlines()[1:]:
        p = line.split("\t")
        if len(p) == 12 and p[11].strip():
            out.append({"t": p[11].strip(), "x": int(p[6]), "y": int(p[7]), "w": int(p[8]), "h": int(p[9])})
    return out


def heading_values(key):
    """C1: the act number as it can be printed in a heading ("2007-014", "014-2007", "07-014", "014/07" -> digits)."""
    m = re.search(r"(\d+)-(\d{4})$", key)
    if not m:
        return []
    n, y = m.group(1), m.group(2); n3 = n.zfill(3)
    return list(dict.fromkeys([y + n3, n3 + y, y[2:] + n3, n3 + y[2:], y + n, n + y] + ([n] if len(n) >= 3 else [])))


def key_values(rec, other, check):
    """The digit strings to find on this edition's page: for amounts, the numbers this edition prints that the other does not (else all);
    for dates, the day and the year of this edition's date."""
    if check == "C1_fr_ar_date":
        d = rec.get("date_iso") or ""
        y, m, dd = (d.split("-") + ["", "", ""])[:3]
        return [x for x in {dd.lstrip("0"), dd, y} if x]
    def nums(s):
        s = re.sub(r"^\s*(?:art(?:icle)?\.?\s*\d+\s*(?:er)?\s*[:.\-–]?|المادة\s*\d+\s*[:.\-–]?)", "", (s or "").translate(DIGT), flags=re.I)
        return [re.sub(r"\D", "", m) for m in re.findall(r"\d(?:[\d.,]|\s(?=\d{3}(?!\d)))*", s)]
    mine, theirs = nums(rec.get("text_as_printed")), nums((other or {}).get("text_as_printed"))
    diff = [n for n in mine if n not in theirs and len(n) >= 3] or [n for n in mine if n not in theirs and len(n) >= 2]
    return diff or [n for n in mine if len(n) >= 3]


def crop(im, ws, values, extra=()):
    """Anchor words = their digits form one of the values (a number split over words, "250 000", is joined with its neighbour)."""
    anchors = []
    for i, w in enumerate(ws):
        if not re.search(r"\d", w["t"].translate(DIGT)):
            continue
        group, d = [w], re.sub(r"\D", "", w["t"].translate(DIGT))
        for j in range(i, min(i + 3, len(ws))):
            if j > i:
                if abs(ws[j]["y"] - w["y"]) >= w["h"] or not re.search(r"\d|^[-–/.]$", ws[j]["t"]):
                    break
                group.append(ws[j]); d += re.sub(r"\D", "", ws[j]["t"].translate(DIGT))
            if d in values:
                box = (min(g["x"] for g in group), min(g["y"] for g in group), max(g["x"] + g["w"] for g in group), max(g["y"] + g["h"] for g in group))
                anchors.append((d, box)); break
    if not anchors:
        return None, []
    W, H = im.size
    v0, b0 = anchors[0]
    cx = (b0[0] + b0[2]) / 2
    lh = max(18, b0[3] - b0[1])
    left, right = (int(W * 0.04), int(W * 0.53)) if cx < W / 2 else (int(W * 0.47), int(W * 0.96))
    near = [b for v, b in anchors if abs(b[1] - b0[1]) < lh * 6 and left <= (b[0] + b[2]) / 2 <= right]
    day = False
    for w in ws:
        if extra and re.sub(r"\D", "", w["t"]) in extra and 0 <= w["y"] - b0[1] < lh * 2.5 and left <= w["x"] <= right:
            near.append((w["x"], w["y"], w["x"] + w["w"], w["y"] + w["h"])); day = True; break
    found_vals = {v for v, b in anchors if abs(b[1] - b0[1]) < lh * 6}
    if (extra and not day) or (not extra and not (any(len(v) >= 4 for v in found_vals) or len(found_vals) >= 2)):
        return None, []
    top, bot = max(0, min(b[1] for b in near) - int(lh * 2.6)), min(H, max(b[3] for b in near) + int(lh * 2.6))
    c = im.crop((left, top, right, bot)).convert("RGB")
    dr = ImageDraw.Draw(c, "RGBA")
    for b in near:
        dr.rectangle((b[0] - left - 4, b[1] - top - 4, b[2] - left + 4, b[3] - top + 4), outline=(200, 30, 30, 255), width=3, fill=(255, 220, 0, 60))
    return c, [[b[0] - left, b[1] - top, b[2] - left, b[3] - top] for b in near]


def one(task):
    key, ed, rec, other, check = task
    pg = rec.get("page") or (1 if check == "C7_issue_date" else None)
    pdf = pdf_path(rec["file"])
    if not pdf or not pg:
        return key, ed, None
    hid = hashlib.sha1(key.encode()).hexdigest()[:12]
    if os.path.exists(os.path.join(OUT, f"{hid}-{ed}.webp")):
        return key, ed, {"file": rec["file"], "page": pg, "img": f"data/finding-crops/{hid}-{ed}.webp", "reused": True}
    im = render(pdf, pg)
    ws = words(im)
    if check == "C1_fr_ar_date":
        vals = heading_values(key)
        dd = ((rec.get("date_iso") or "--").split("-") + ["", ""])[2]
        c, boxes = crop(im, ws, vals, extra=[x for x in {dd, dd.lstrip("0")} if x])
    else:
        vals = key_values(rec, other, check)
        c, boxes = crop(im, ws, vals)
    if c is None:
        return key, ed, {"file": rec["file"], "page": pg, "values": vals, "img": None}
    name = f"{hid}-{ed}.webp"
    c.save(os.path.join(OUT, name), "WEBP", quality=82)
    return key, ed, {"file": rec["file"], "page": pg, "values": vals, "img": f"data/finding-crops/{name}", "boxes": boxes}


def main():
    os.makedirs(OUT, exist_ok=True)
    rc = {json.loads(l)["key"]: json.loads(l) for l in open(os.path.join(F, "recheck-3.jsonl")) if l.strip()}
    fs = {json.loads(l)["key"]: json.loads(l) for l in open(os.path.join(F, "verified.jsonl")) if l.strip()}
    tasks = []
    for k, r in rc.items():
        if r["verdict"] != "CONFIRMED_3" or k not in fs:
            continue
        f = fs[k]
        for ed in ("fr", "ar"):
            if isinstance(f.get(ed), dict) and f[ed].get("file"):
                tasks.append((k, ed, f[ed], f.get("ar" if ed == "fr" else "fr"), f["check"]))
        if isinstance(f.get("page"), dict) and f["page"].get("file"):
            tasks.append((k, "ar" if f["page"]["file"].endswith("-ar.pdf") else "fr", f["page"], None, f["check"]))
    if "--limit" in sys.argv:
        tasks = tasks[:int(sys.argv[sys.argv.index("--limit") + 1])]
    idx_p = os.path.join(OUT, "index.json")
    idx = json.load(open(idx_p)) if os.path.exists(idx_p) else {}
    tasks = [t for t in tasks if not (idx.get(t[0], {}).get(t[1]) or {}).get("img")]
    ok = 0
    with ThreadPoolExecutor(3) as ex:
        for k, (key, ed, res) in enumerate(ex.map(one, tasks), 1):
            if res:
                idx.setdefault(key, {})[ed] = res; ok += bool(res.get("img"))
            if k % 25 == 0:
                json.dump(idx, open(idx_p, "w"), ensure_ascii=False)
    json.dump(idx, open(idx_p, "w"), ensure_ascii=False)
    print(f"{len(tasks)} edition pages; {ok} crops with the number found -> {OUT}")


if __name__ == "__main__":
    main()
