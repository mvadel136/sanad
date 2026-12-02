"""SANAD-MR OCR test on Amazon Bedrock (Frankfurt). Run through ./sanad-run (session variables), e.g.:
  ./sanad-run uv run --with boto3 --with pillow python bench.py --pages pages-step1.json --models opus-5.5,haiku-5.5 --stop-usd 25

For every (page, model): the page is rendered once to PNG, sent with the fixed instruction through the Converse API,
and the raw response, model ID, token counts, time and cost are saved in runs/<model>/<page-key>.json (never overwritten).
Every paid call is appended to ledger.jsonl. Before each call the tool checks: ledger total + worst-case cost of this call
<= --stop-usd, otherwise it stops. No AWS resource is created.
"""
import argparse, hashlib, io, json, os, subprocess, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, as_completed

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
CORPUS = os.environ.get("SANAD_CORPUS") or os.path.expanduser("~/Desktop/aiokay/data")
PROMPT = ("Transcribe this page exactly as printed. Keep the reading order. Mark tables. "
          "Do not correct, translate or summarise anything. Output only the text.")
PROMPT_SHA = hashlib.sha256(PROMPT.encode()).hexdigest()[:12]
MAX_TOKENS = int(os.environ.get("SANAD_OCR_MAXTOK", "16000"))
LOCK = threading.Lock()


def ledger_total():
    p = os.path.join(HERE, "ledger.jsonl")
    if not os.path.exists(p):
        return 0.0
    return sum(json.loads(l)["cost_usd"] for l in open(p) if l.strip())


def render(page, dpi, max_edge):
    """Render one PDF page to grayscale PNG bytes, long edge <= max_edge. Cached in pages/."""
    os.makedirs(os.path.join(HERE, "pages"), exist_ok=True)
    out = os.path.join(HERE, "pages", f"{page['key']}_d{dpi}_e{max_edge}.png")
    if not os.path.exists(out):
        if page.get("image"):
            im = Image.open(os.path.join(HERE, page["image"])).convert("L")
        else:
            pdf = os.path.join(CORPUS, page["path"])
            raw = subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(page["page"]), "-l",
                                  str(page["page"]), pdf], capture_output=True, check=True).stdout
            im = Image.open(io.BytesIO(raw))
        if max(im.size) > max_edge:
            s = max_edge / max(im.size)
            im = im.resize((round(im.size[0] * s), round(im.size[1] * s)), Image.LANCZOS)
        im.save(out, optimize=True)
    data = open(out, "rb").read()
    w, h = Image.open(io.BytesIO(data)).size
    return data, w, h, hashlib.sha256(data).hexdigest()


def split_halves(page, dpi):
    """Top/bottom halves cut on the whitest row near the middle (no text line cut), each at full source
    resolution, shrunk only to Claude's high-res cap (long edge 2576 px, ~4784 image tokens = w*h/784)."""
    import numpy as np
    if page.get("image"):
        im = Image.open(os.path.join(HERE, page["image"])).convert("L")
    else:
        raw = subprocess.run(["pdftoppm", "-r", str(dpi), "-gray", "-png", "-f", str(page["page"]), "-l", str(page["page"]),
                              os.path.join(CORPUS, page["path"])], capture_output=True, check=True).stdout
        im = Image.open(io.BytesIO(raw)).convert("L")
    a = np.asarray(im, dtype=np.float32); h = a.shape[0]
    lo, hi = int(h * 0.42), int(h * 0.58)
    rows = a[lo:hi].mean(axis=1)
    cut = lo + int(np.argmax(rows))
    outs = []
    for i, box in enumerate([(0, 0, im.size[0], cut), (0, cut, im.size[0], h)]):
        t = im.crop(box)
        s = min(1.0, 2576 / max(t.size), (4700 * 784 / (t.size[0] * t.size[1])) ** 0.5)
        if s < 1:
            t = t.resize((round(t.size[0] * s), round(t.size[1] * s)), Image.LANCZOS)
        b = io.BytesIO(); t.save(b, format="PNG", optimize=True)
        p = os.path.join(HERE, "pages", f"{page['key']}_half{i + 1}_d{dpi}.png"); t.save(p)
        outs.append(b.getvalue())
    return outs


def call(client, mk, m, page, img, w, h, img_sha, args):
    d = os.path.join(HERE, "runs", args.variant, mk)
    os.makedirs(d, exist_ok=True)
    out = os.path.join(d, f"{page['key']}.json")
    if os.path.exists(out):
        return mk, page["key"], "exists", 0.0
    worst = (8000 * m["in"] + MAX_TOKENS * m["out"]) / 1e6
    with LOCK:
        spent = ledger_total()
        if spent + worst > args.stop_usd:
            return mk, page["key"], f"STOP budget (spent {spent:.2f} + worst {worst:.2f} > {args.stop_usd})", 0.0
    if args.tiles == 2:
        halves = split_halves(page, args.dpi)
        content = [{"text": "The two images are the top half and the bottom half of one page, in this order."}]
        content += [{"image": {"format": "png", "source": {"bytes": b}}} for b in halves] + [{"text": PROMPT}]
    else:
        content = [{"image": {"format": "png", "source": {"bytes": img}}}, {"text": PROMPT}]
    req = dict(modelId=m["id"],
               messages=[{"role": "user", "content": content}],
               inferenceConfig={"maxTokens": MAX_TOKENS})
    t0 = time.time()
    try:
        r = client.converse(**req)
    except (BotoCoreError,) as e:
        with LOCK:
            with open(os.path.join(HERE, "timeouts.jsonl"), "a") as f:
                f.write(json.dumps({"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "model": mk, "page": page["key"],
                                    "error": type(e).__name__, "worst_cost_usd": round(worst, 4)}) + "\n")
        import socket
        for _ in range(180):
            try:
                socket.create_connection(("bedrock-runtime.eu-central-1.amazonaws.com", 443), timeout=5).close(); break
            except OSError:
                time.sleep(10)
        try:
            t0 = time.time(); r = client.converse(**req)
        except Exception as e2:
            return mk, page["key"], f"ERROR {type(e2).__name__} (after wait): {e2}", 0.0
    except ClientError as e:
        msg = str(e)
        if "temperature" in msg.lower():
            req["inferenceConfig"].pop("temperature")
            t0 = time.time()
            try:
                r = client.converse(**req)
            except ClientError as e2:
                return mk, page["key"], f"ERROR {e2.response['Error'].get('Code')}: {e2}", 0.0
        else:
            return mk, page["key"], f"ERROR {e.response['Error'].get('Code')}: {e}", 0.0
    dt = time.time() - t0
    u = r.get("usage", {})
    cost = (u.get("inputTokens", 0) * m["in"] + u.get("cacheWriteInputTokens", 0) * m["in"] * 1.25
            + u.get("cacheReadInputTokens", 0) * m["in"] * 0.1 + u.get("outputTokens", 0) * m["out"]) / 1e6
    r.pop("ResponseMetadata", None)
    rec = {"model_key": mk, "model_id": m["id"], "route": m["route"], "page": page, "variant": args.variant,
           "tiles": args.tiles, "image": {"width": w, "height": h, "bytes": len(img), "sha256": img_sha, "dpi": args.dpi, "max_edge": args.max_edge},
           "prompt": PROMPT, "prompt_sha": PROMPT_SHA, "inference_config": req["inferenceConfig"],
           "latency_s": round(dt, 2), "usage": u, "cost_usd": round(cost, 6),
           "price_per_mtok": {"in": m["in"], "out": m["out"]}, "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "response": r}
    with LOCK:
        json.dump(rec, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)
        with open(os.path.join(HERE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"ts": rec["ts"], "variant": args.variant, "model": mk, "page": page["key"],
                                "in": u.get("inputTokens"), "out": u.get("outputTokens"), "cost_usd": rec["cost_usd"],
                                "latency_s": rec["latency_s"], "stop": r.get("stopReason")}) + "\n")
    return mk, page["key"], f"ok in={u.get('inputTokens')} out={u.get('outputTokens')} ${cost:.4f} {dt:.0f}s {r.get('stopReason')}", cost


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--stop-usd", type=float, required=True)
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--max-edge", type=int, default=2000)
    ap.add_argument("--variant", default="full")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--tiles", type=int, default=1)
    args = ap.parse_args()
    assert os.environ.get("SANAD_AWS") == "1", "run through ./sanad-run"
    models = json.load(open(os.path.join(HERE, "models.json")))
    pages = json.load(open(args.pages))
    client = boto3.client("bedrock-runtime", region_name="eu-central-1",
                          config=Config(retries={"max_attempts": 1, "mode": "standard"}, connect_timeout=20, read_timeout=240))
    jobs = []
    with ThreadPoolExecutor(args.workers) as ex:
        for page in pages:
            img, w, h, sha = render(page, args.dpi, args.max_edge)
            for mk in args.models.split(","):
                jobs.append(ex.submit(call, client, mk, models[mk], page, img, w, h, sha, args))
        for j in as_completed(jobs):
            try:
                mk, key, status, _ = j.result()
            except Exception as e:
                print(f"{'?':12s} {'?':40s} ERROR {type(e).__name__}: {str(e)[:200]}", flush=True)
                continue
            print(f"{mk:12s} {key:40s} {status[:300]}", flush=True)
    print(f"ledger total: ${ledger_total():.4f}")


if __name__ == "__main__":
    main()
