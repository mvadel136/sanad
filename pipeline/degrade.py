"""Make scan-like images of born-digital pages whose truth is known (ADR-012 'exact truth with simulated scan damage').
Usage: uv run --with pillow --with numpy python degrade.py pages-step1.json pages-step2.json pages-step3.json
Real Gazette scans (measured with pdfimages): 1-bit CCITT/JBIG2, 200-300 ppi, speckle noise, thickened or broken strokes,
slight skew. Two levels, seeded per page:
  deg1 (medium): 300 dpi, blur 0.8, noise 18, threshold 150, speckle 0.15%, skew 0.4-0.8 deg
  deg2 (heavy):  200 dpi, blur 1.1, noise 30, threshold 120 (thinner, broken strokes), speckle 0.4%, skew 0.8-1.4 deg
Writes degraded/<key>-degN.png (1-bit PNG) and pages-degraded.json (same truth keys: sha256 + page).
"""
import hashlib, io, json, os, random, subprocess, sys
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.path.expanduser("~/Desktop/aiokay/data")
LEVELS = {"deg1": dict(dpi=300, blur=0.8, noise=18, thr=150, speck=0.0015, skew=(0.4, 0.8)),
          "deg2": dict(dpi=200, blur=1.1, noise=30, thr=120, speck=0.004, skew=(0.8, 1.4)),
          "deg3": dict(dpi=300, blur=1.6, noise=34, thr=112, speck=0.004, skew=(0.8, 1.4))}


def degrade(page, lvl, P):
    seed = int(hashlib.sha256(f"{page['key']}{lvl}".encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed); rng = np.random.default_rng(seed)
    raw = subprocess.run(["pdftoppm", "-r", str(P["dpi"]), "-gray", "-png", "-f", str(page["page"]), "-l", str(page["page"]),
                          os.path.join(CORPUS, page["path"])], capture_output=True, check=True).stdout
    im = Image.open(io.BytesIO(raw)).convert("L").filter(ImageFilter.GaussianBlur(P["blur"]))
    a = np.asarray(im, dtype=np.float32) + rng.normal(0, P["noise"], (im.size[1], im.size[0]))
    b = np.where(a < P["thr"], 0, 255).astype(np.uint8)
    m = rng.random(b.shape)
    b[m < P["speck"] / 2] = 0; b[m > 1 - P["speck"] / 2] = 255
    im = Image.fromarray(b).rotate(rnd.choice([-1, 1]) * rnd.uniform(*P["skew"]), resample=Image.NEAREST, fillcolor=255, expand=False)
    return im.convert("1")


def main(files):
    os.makedirs(os.path.join(HERE, "degraded"), exist_ok=True)
    out = []
    for f in files:
        for page in json.load(open(f)):
            if page["group"] not in ("exact_truth", "T3c"):
                continue
            for lvl, P in LEVELS.items():
                q = dict(page); q["key"] = f"{page['key']}-{lvl}"; q["group"] = f"{page['group']}+{lvl}"
                q["image"] = os.path.join("degraded", q["key"] + ".png")
                if not os.path.exists(os.path.join(HERE, q["image"])):
                    degrade(page, lvl, P).save(os.path.join(HERE, q["image"]), optimize=True)
                out.append(q)
    out_deg12 = [q for q in out if not q["key"].endswith("deg3")]
    json.dump(out_deg12, open(os.path.join(HERE, "pages-degraded.json"), "w"), indent=1)
    json.dump([q for q in out if q["key"].endswith("deg3")], open(os.path.join(HERE, "pages-deg3.json"), "w"), indent=1)
    print(len(out), "degraded pages")


if __name__ == "__main__":
    main(sys.argv[1:])
