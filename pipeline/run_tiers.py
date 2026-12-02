"""Unattended driver for the tier OCR (owner's plan, 23 Nov 2026). Runs bench.py chunk by chunk.
Usage: ./sanad-run uv run -q --with boto3 --with pillow python run_tiers.py --pages pages-tiers-p1.json --cap 520
- skips pages already read (bench.py never overwrites); retries failed pages up to 3 passes per chunk
- stops when the ledger reaches --cap (bench.py also has the hard stop --stop-usd 1200)
- if the AWS session expired: writes NEEDS-SANAD-LOGIN in the status file and waits (checks every 5 min), then resumes
- deletes each finished chunk's rendered PNGs (disk is 95% full); status in tiers-status.json
"""
import argparse, json, os, subprocess, sys, time
import boto3

HERE = os.path.dirname(os.path.abspath(__file__))
HARD_STOP = float(os.environ.get("SANAD_OCR_HARD_STOP", "1200"))
STATUS_NAME = "x"


def ledger_total():
    return sum(json.loads(l)["cost_usd"] for l in open(os.path.join(HERE, "ledger.jsonl")) if l.strip())


def status(**kw):
    p = os.path.join(HERE, "tiers-status-" + os.path.basename(STATUS_NAME) + ".json")
    s = json.load(open(p)) if os.path.exists(p) else {}
    s.update(kw, ts=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()))
    json.dump(s, open(p + ".tmp", "w"), indent=1); os.replace(p + ".tmp", p)


def session_ok():
    try:
        boto3.session.Session().client("sts", region_name="eu-central-1").get_caller_identity(); return True
    except Exception as e:
        m = str(e)
        auth = ("ExpiredToken", "expired", "InvalidClientTokenId", "UnrecognizedClient", "InvalidAccessKeyId", "SignatureDoesNotMatch",
                "AccessDenied", "not authorized", "AccountProblem", "OptInRequired")
        return not any(a.lower() in m.lower() for a in auth)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pages", required=True); ap.add_argument("--cap", type=float, required=True)
    ap.add_argument("--chunk", type=int, default=200); ap.add_argument("--workers", type=int, default=10)
    ap.add_argument("--variant", default="tiers"); ap.add_argument("--model", default="gpt-6.2-sol")
    a = ap.parse_args(); global STATUS_NAME; STATUS_NAME = a.pages[:-5]
    assert a.cap <= HARD_STOP
    pages = json.load(open(a.pages)); outdir = os.path.join(HERE, "runs", a.variant, a.model)
    os.makedirs(os.path.join(HERE, "chunks"), exist_ok=True)
    done = lambda p: os.path.exists(os.path.join(outdir, p["key"] + ".json"))
    t0, n0 = time.time(), sum(done(p) for p in pages)
    for ci in range(0, len(pages), a.chunk):
        chunk = pages[ci:ci + a.chunk]
        for attempt in range(3):
            todo = [p for p in chunk if not done(p)]
            if not todo:
                break
            if ledger_total() >= a.cap:
                status(list=a.pages, state=f"STOPPED at cap ${a.cap}", ledger=round(ledger_total(), 2)); print("cap reached"); return
            while not session_ok():
                status(list=a.pages, state="NEEDS-SANAD-LOGIN (AWS session expired; run sanad-login, the run resumes by itself)")
                print("session expired, waiting", flush=True); time.sleep(300)
            cf = os.path.join(HERE, "chunks", f"{os.path.basename(a.pages)[:-5]}-{ci:06d}.json")
            json.dump(todo, open(cf, "w"), ensure_ascii=False)
            r = subprocess.run([sys.executable, os.path.join(HERE, "bench.py"), "--pages", cf, "--models", a.model,
                                "--stop-usd", str(HARD_STOP), "--variant", a.variant, "--workers", str(a.workers)],
                               capture_output=True, text=True)
            out = r.stdout + r.stderr
            errs = [l for l in out.splitlines() if "ERROR" in l or "Traceback" in l]
            with open(os.path.join(HERE, "tiers-errors.log"), "a") as f:
                f.writelines(l[:400] + "\n" for l in errs)
            if any("STOP budget" in l for l in out.splitlines()):
                status(list=a.pages, state="STOPPED hard budget", ledger=round(ledger_total(), 2)); return
            if errs:
                time.sleep(60 * (attempt + 1))
        for p in chunk:
            if done(p):
                png = os.path.join(HERE, "pages", f"{p['key']}_d200_e2000.png")
                if os.path.exists(png):
                    os.remove(png)
        n = sum(done(p) for p in pages); rate = (n - n0) / max(1, time.time() - t0) * 60
        status(list=a.pages, state="running", done=n, total=len(pages), ledger=round(ledger_total(), 2),
               pages_per_min=round(rate, 1), eta_h=round((len(pages) - n) / max(rate, 0.1) / 60, 1),
               failed_in_list=sum(1 for p in pages[:ci + a.chunk] if not done(p)))
        print(f"{n}/{len(pages)} ledger ${ledger_total():.2f} {rate:.1f} p/min", flush=True)
    status(list=a.pages, state="FINISHED", done=sum(done(p) for p in pages), total=len(pages), ledger=round(ledger_total(), 2))


if __name__ == "__main__":
    main()
