"""Same OCR test with Google Gemini (owner's Google key, NOT the ITU credit). Separate ledger: ledger-gemini.jsonl.
Usage: python -I gemini_bench.py --pages pages-step1.json --models gemini-3.8-flash --stop-usd 5 [--res HIGH|ULTRA_HIGH|none] [--thinking low]
Key read from ~/Desktop/ige-detachement/video-plateforme/.env (GEMINI_API_KEY), never printed or saved.
Prices (USD / 1M tokens, ai.google.dev/gemini-api/docs/pricing, read 2026-11-21; thinking billed as output):
  gemini-3.8-flash 0.75 / 3.75 ; gemini-4-argon 2 / 10 (introductory to 30 Nov) ; gemini-3.1-pro-preview 2 / 12
Same page images (pages/*.png) and same instruction as bench.py. Records in runs/<variant>/<model>/<page>.json.
"""
import argparse, base64, hashlib, json, os, threading, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
PRICES = {"gemini-3.8-flash": (0.75, 3.75), "gemini-4-argon": (2.0, 10.0), "gemini-3.1-pro-preview": (2.0, 12.0)}
PROMPT = ("Transcribe this page exactly as printed. Keep the reading order. Mark tables. "
          "Do not correct, translate or summarise anything. Output only the text.")
LOCK = threading.Lock()
LEDGER = os.path.join(HERE, "ledger-gemini.jsonl")


def key():
    for line in open(os.path.expanduser("~/Desktop/ige-detachement/video-plateforme/.env")):
        if line.startswith("GEMINI_API_KEY="):
            return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise SystemExit("no GEMINI_API_KEY")


def spent():
    return sum(json.loads(l)["cost_usd"] for l in open(LEDGER)) if os.path.exists(LEDGER) else 0.0


def call(k, model, page, args):
    d = os.path.join(HERE, "runs", args.variant, model); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f"{page['key']}.json")
    if os.path.exists(out):
        return model, page["key"], "exists"
    pin, pout = PRICES[model]
    worst = (5000 * pin + 32000 * pout) / 1e6
    with LOCK:
        if spent() + worst > args.stop_usd:
            return model, page["key"], f"STOP budget {spent():.2f}"
    img_path = os.path.join(HERE, "pages", f"{page['key']}_d200_e2000.png")
    img = open(img_path, "rb").read()
    part = {"inline_data": {"mime_type": "image/png", "data": base64.b64encode(img).decode()}}
    gen = {"maxOutputTokens": 32000}
    if args.thinking != "none":
        gen["thinkingConfig"] = {"thinkingLevel": args.thinking}
    if args.res == "ULTRA_HIGH_PART":
        part["mediaResolution"] = {"level": "MEDIA_RESOLUTION_ULTRA_HIGH"}
    elif args.res != "none":
        gen["mediaResolution"] = f"MEDIA_RESOLUTION_{args.res}"
    body = {"contents": [{"role": "user", "parts": [part, {"text": PROMPT}]}], "generationConfig": gen}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                                 data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": k})
    t0 = time.time()
    for attempt in range(5):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=600)); break
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:400]
            if e.code in (429, 500, 503) and attempt < 4:
                time.sleep(5 * 2 ** attempt); continue
            return model, page["key"], f"ERROR {e.code}: {msg}"
    dt = time.time() - t0
    um = r.get("usageMetadata", {})
    out_tok = um.get("candidatesTokenCount", 0) + um.get("thoughtsTokenCount", 0)
    cost = (um.get("promptTokenCount", 0) * pin + out_tok * pout) / 1e6
    text = "".join(p.get("text", "") for c in r.get("candidates", []) for p in c.get("content", {}).get("parts", [])
                   if not p.get("thought"))
    rec = {"model_key": model, "model_id": model, "route": "google-ai-studio", "page": page, "variant": args.variant,
           "image": {"path": img_path, "sha256": hashlib.sha256(img).hexdigest()},
           "prompt": PROMPT, "generation_config": gen, "latency_s": round(dt, 2),
           "usage": {"inputTokens": um.get("promptTokenCount", 0), "outputTokens": out_tok, "raw": um},
           "cost_usd": round(cost, 6), "price_per_mtok": {"in": pin, "out": pout},
           "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "response": {"output": {"message": {"content": [{"text": text}]}},
                        "stopReason": (r.get("candidates") or [{}])[0].get("finishReason"), "raw": r}}
    with LOCK:
        json.dump(rec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        with open(LEDGER, "a") as f:
            f.write(json.dumps({"ts": rec["ts"], "variant": args.variant, "model": model, "page": page["key"],
                                "in": um.get("promptTokenCount"), "out": out_tok, "cost_usd": rec["cost_usd"],
                                "latency_s": rec["latency_s"], "stop": rec["response"]["stopReason"]}) + "\n")
    det = um.get("promptTokensDetails")
    return model, page["key"], f"ok prompt={um.get('promptTokenCount')} {det} out={um.get('candidatesTokenCount')} think={um.get('thoughtsTokenCount')} ${cost:.4f} {dt:.0f}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True); ap.add_argument("--models", required=True)
    ap.add_argument("--stop-usd", type=float, required=True); ap.add_argument("--variant", default="full")
    ap.add_argument("--res", default="HIGH"); ap.add_argument("--thinking", default="low")
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args()
    k = key()
    pages = json.load(open(args.pages))
    with ThreadPoolExecutor(args.workers) as ex:
        jobs = [ex.submit(call, k, m, p, args) for p in pages for m in args.models.split(",")]
        for j in as_completed(jobs):
            print(*j.result(), flush=True)
    print(f"gemini ledger total: ${spent():.4f}")


if __name__ == "__main__":
    main()
