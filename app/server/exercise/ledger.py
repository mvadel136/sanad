"""Decision ledger of an error exercise (plan AG3, 27 Nov 2026): append-only JSON lines, each record chained to the previous one
(C_n = SHA-256(C_{n-1} || canonical record_n), Crosby & Wallach 2009), so an edit, insertion or deletion anywhere breaks verify().

Every record is shaped three ways at once, so a reviewer can read it with the vocabulary they know:
  - OpenTelemetry GenAI span fields (names "aligned with" the conventions, which are still marked Development): trace_id = the exercise,
    span_id / parent_span_id, operation = invoke_workflow | invoke_agent | execute_tool | chat | guard | human_decision | deliver_message,
    agent, provider, model;
  - W3C PROV: prov.activity, prov.wasAssociatedWith (the agent), prov.used / prov.generated (ids of messages, evidence, artifacts);
  - A2A 1.0 objects when the record carries one (a2a.kind = task | message | artifact | status): contextId = the exercise.
Message text and evidence stay in this local file (never sent elsewhere); scenario data is synthetic, laws are public texts.
Exports: Ledger(path, trace_id).write(operation, agent, payload, **fields) -> record; verify(path) -> (ok, n, first_bad_seq, head);
         anchor(run_id, n, head) ; verify_anchored(path, run_id) -> dict
Review 27 Nov: a chain only proves the file agrees with itself (a run cut short, or edited with every later hash recomputed, still
verifies). So the head of every run is also ANCHORED outside the run folder: an append-only file (data/exercise-anchors.jsonl), each line
signed with an HMAC-SHA256 key kept outside the project (~/.config/sanad/ledger-hmac.key, created once, mode 600; SANAD_LEDGER_KEY
overrides the path). verify_anchored() compares the file with the last signed anchor of its run: a cut, a rewrite or a forged anchor fails.
"""
import hashlib, hmac, json, os, secrets, sys, time

GENESIS = "0" * 64


def _canon(rec):
    return json.dumps({k: v for k, v in rec.items() if k != "hash"}, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _digest(rec):
    return hashlib.sha256((rec["prev"] + _canon(rec)).encode()).hexdigest()


def new_id(n=8):
    return secrets.token_hex(n)


class Ledger:
    def __init__(self, path, trace_id):
        self.path, self.trace_id = path, trace_id
        self.seq, self.prev = 0, GENESIS
        if os.path.exists(path):
            ok, n, bad, head = verify(path)
            if not ok:
                raise ValueError(f"ledger {path} is broken at record {bad}; not appending")
            self.seq, self.prev = n, head

    def write(self, operation, agent, payload, *, parent=None, span_id=None, step=None, round=None, sim_date=None,
              provider=None, model=None, prov=None, a2a=None, name=None):
        rec = {"seq": self.seq, "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "trace_id": self.trace_id,
               "span_id": span_id or new_id(), "parent_span_id": parent, "name": name or f"{operation} {agent}".strip(),
               "operation": operation, "agent": agent, "provider": provider, "model": model, "step": step, "round": round,
               "sim_date": sim_date, "prov": prov or {}, "a2a": a2a, "payload": payload, "prev": self.prev}
        rec["hash"] = _digest(rec)
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.seq, self.prev = self.seq + 1, rec["hash"]
        return rec


def verify(path):
    """Recompute the chain. Returns (ok, records checked, seq of the first broken record or None, head hash).
    A line that is not a JSON object (damaged file) is reported as broken, never raised (review 27 Nov)."""
    prev, n = GENESIS, 0
    with open(path, encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                ok = isinstance(rec, dict) and rec.get("prev") == prev and rec.get("seq") == n and _digest(rec) == rec.get("hash")
            except (ValueError, TypeError, KeyError):
                ok = False
            if not ok:
                return False, n, n, prev
            prev, n = rec["hash"], n + 1
    return True, n, None, prev


ANCHORS = os.environ.get("SANAD_EXERCISE_ANCHORS") or os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
                                                                   "data", "exercise-anchors.jsonl")


def _key():
    p = os.environ.get("SANAD_LEDGER_KEY") or os.path.expanduser("~/.config/sanad/ledger-hmac.key")
    if os.environ.get("SANAD_LEDGER_KEY") and not os.path.exists(p):
        raise RuntimeError(f"SANAD_LEDGER_KEY={p} does not exist: copy the project's run-signing key there first")
    if not os.path.exists(p):
        os.makedirs(os.path.dirname(p), exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, secrets.token_hex(32).encode()); os.close(fd)
    return open(p, "rb").read().strip()


def anchor(run_id, n, head):
    """Append a signed anchor (run, record count, head hash, time) outside the run folder."""
    rec = {"run_id": run_id, "records": n, "head": head, "time_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    rec["hmac"] = hmac.new(_key(), json.dumps(rec, sort_keys=True).encode(), hashlib.sha256).hexdigest()
    os.makedirs(os.path.dirname(ANCHORS), exist_ok=True)
    with open(ANCHORS, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    return rec


def verify_anchored(path, run_id):
    """Chain check + comparison with the last signed anchor of this run. Returns a dict for the API and the selftest."""
    ok, n, bad, head = verify(path)
    last = None
    if os.path.exists(ANCHORS):
        for line in open(ANCHORS, encoding="utf-8"):
            try:
                a = json.loads(line)
            except ValueError:
                continue
            if a.get("run_id") == run_id:
                last = a
    if not last:
        return {"ok": False, "chain_ok": ok, "records": n, "first_bad": bad, "head": head, "anchor": "missing"}
    body = {k: last[k] for k in ("run_id", "records", "head", "time_utc")}
    sig_ok = hmac.compare_digest(last.get("hmac", ""), hmac.new(_key(), json.dumps(body, sort_keys=True).encode(), hashlib.sha256).hexdigest())
    match = ok and sig_ok and last["records"] == n and last["head"] == head
    return {"ok": match, "chain_ok": ok, "records": n, "first_bad": bad, "head": head, "anchor_records": last["records"],
            "anchor_head": last["head"], "anchor_signed": sig_ok, "anchor_time": last["time_utc"]}


def records(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


if __name__ == "__main__":
    ok, n, bad, head = verify(sys.argv[1])
    print(f"{'CHAIN OK' if ok else 'CHAIN BROKEN at record ' + str(bad)}: {n} records checked; head {head[:16]}")
    sys.exit(0 if ok else 1)
