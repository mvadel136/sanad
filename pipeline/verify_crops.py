"""Second reading of the proof images (27 Nov 2026, owner: every claim read twice): each crop made by make_finding_crops.py (OCR anchors)
is read by a vision model (Claude Haiku 5.5, Bedrock EU), which copies ONLY what is inside the red boxes. A crop is kept when the digits
it reads equal one of the values the crop was cut for (C3/C4: the figure; C1: the act number or the day); otherwise the crop is
removed from the index (the site then shows the page link only). Result per crop in index.json: "crop_check": {"read": ..., "ok": bool}.
Usage: ./sanad-run uv run -q --with boto3 python verify_crops.py --stop-usd 2100
"""
import argparse, concurrent.futures as cf, json, os, re, threading, time

import boto3
from botocore.config import Config

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.expanduser("~/Desktop/ai4good-uae-hackathon/submission/sanad-app/web")
IDX = os.path.join(OUT, "data", "finding-crops", "index.json")
MODEL, PIN, POUT = "eu.anthropic.claude-haiku-5-5", 0.11, 0.55
DIGT = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")
LOCK = threading.Lock()
PROMPT = ("This image is a line cut from a printed page; one or more words are inside RED boxes. Copy exactly, character by character, "
          "the text inside each red box (keep digits, dots and spaces as printed; [?] for unreadable characters). "
          'JSON only: {"boxes": ["...", "..."]}')


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--stop-usd", type=float, required=True); a = ap.parse_args()
    cl = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(read_timeout=120, retries={"max_attempts": 3}))
    idx = json.load(open(IDX))
    tasks = [(k, ed) for k, v in idx.items() for ed, x in v.items() if x.get("img") and "crop_check" not in x]
    base = sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip()); spent = [0.0]
    print(len(tasks), "crops to read", flush=True)

    def one(t):
        k, ed = t
        if base + spent[0] > a.stop_usd - 0.5:
            return None
        x = idx[k][ed]
        img = open(os.path.join(OUT, x["img"]), "rb").read()
        for attempt in range(5):
            try:
                r = cl.converse(modelId=MODEL, messages=[{"role": "user", "content": [{"image": {"format": "webp", "source": {"bytes": img}}}, {"text": PROMPT}]}],
                                inferenceConfig={"maxTokens": 3000}); break
            except Exception as e:
                time.sleep(10 * (attempt + 1))
        else:
            return None
        u = r["usage"]; cost = (u["inputTokens"] * PIN + u["outputTokens"] * POUT) / 1e6
        raw = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        i = raw.find("{")
        try:
            boxes = json.JSONDecoder().raw_decode(raw[i:])[0].get("boxes") or []
        except Exception:
            boxes = []
        digits = [re.sub(r"\D", "", str(b).translate(DIGT)) for b in boxes]
        vals = [re.sub(r"\D", "", str(v)) for v in (x.get("values") or [])]
        ok = bool(vals) and any(d and (d in vals or any(d == v.lstrip("0") or d.lstrip("0") == v.lstrip("0") for v in vals)) for d in digits)
        if not vals and x.get("reused"):
            ok = None
        with LOCK:
            spent[0] += cost
            with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "verify-crops", "model": "haiku-5.5",
                                    "page": x["img"][-30:], "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "latency_s": 0}) + "\n")
            x["crop_check"] = {"read": boxes[:6], "ok": ok, "model": MODEL}
        return ok

    from collections import Counter
    c = Counter()
    with cf.ThreadPoolExecutor(8) as ex:
        for v in ex.map(one, tasks):
            c[str(v)] += 1
    json.dump(idx, open(IDX + ".before-crop-check", "w"), ensure_ascii=False)
    for k, v in idx.items():
        for ed, x in v.items():
            if x.get("img") and (x.get("crop_check") or {}).get("ok") is False:
                x["img_withdrawn"] = x.pop("img")
    json.dump(idx, open(IDX, "w"), ensure_ascii=False)
    print("crop readings:", dict(c), f"${spent[0]:.2f}", flush=True)


if __name__ == "__main__":
    main()
