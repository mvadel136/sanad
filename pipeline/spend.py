"""Spending shares of the owner's own Anthropic key, PER MACHINE (1 Dec 2026, after two independent review passes).

The PC and the CNC keep separate copies of ledger.jsonl between syncs, so one total cap could be spent twice. The plan (KEY_PLAN_USD in
keys/budget.env on the PC, secrets/budget.env on the CNC) is split into two shares that add up to it, one per machine:
  PC  (PC_HOST)  share PC_CHAT_SHARE_USD  (the live chat runs here)
  CNC (CNC_HOST) share CNC_SHARE_USD      (agents, re-reads, answer runs)
Every ledger row written since 1 Dec ~15:40 carries "host" (row_host()); a machine's spending = the rows since KEY_START_TS whose host
is that machine. Rows without "host" (written earlier the same day) are classified by their variant: CHAT_VARIANTS -> PC, others -> CNC
(true for every row written so far: only the smoke test, $0.000007, ran on the PC with another variant).
A machine may spend only its own share, whatever the sync state, so the two together stay within the plan. A machine that is neither
host is refused (no share). A paid batch job (Message Batches) writes a reservation row when it is submitted (worst case), released when
it is collected.
CLI: python spend.py {report|stop-here|own-here} <ledger.jsonl> [budget.env]
"""
import json, os, socket, sys

BUDGET_PATHS = [os.environ.get("SANAD_BUDGET_FILE") or "", os.path.expanduser("~/Desktop/ai4good-uae-hackathon/keys/budget.env")]
NEED = ("KEY_BASE_USD", "KEY_PLAN_USD", "KEY_START_TS", "PC_CHAT_SHARE_USD", "CNC_SHARE_USD", "CHAT_VARIANTS", "PC_HOST", "CNC_HOST")


def row_host():
    return socket.gethostname()


def load_budget(path=None):
    for p in ([path] if path else BUDGET_PATHS):
        if p and os.path.exists(p):
            b = dict(l.strip().split("=", 1) for l in open(p) if "=" in l and not l.lstrip().startswith("#"))
            if all(k in b for k in NEED):
                if abs(float(b["PC_CHAT_SHARE_USD"]) + float(b["CNC_SHARE_USD"]) - float(b["KEY_PLAN_USD"])) > 1e-9:
                    raise RuntimeError(f"spending cap: the shares in {p} do not add up to KEY_PLAN_USD")
                return b
    return None


def machine(b, host=None):
    h = host or row_host()
    return "pc" if h == b["PC_HOST"] else "cnc" if h == b["CNC_HOST"] else None


def share(b, m):
    return float(b["PC_CHAT_SHARE_USD"] if m == "pc" else b["CNC_SHARE_USD"])


def by_machine(ledger, b):
    """({'pc': USD, 'cnc': USD, None: USD} since KEY_START_TS, whole ledger total)."""
    cv = set(b["CHAT_VARIANTS"].split(","))
    out, total = {"pc": 0.0, "cnc": 0.0, None: 0.0}, 0.0
    for l in open(ledger):
        if not l.strip():
            continue
        r = json.loads(l); c = r.get("cost_usd", 0) or 0; total += c
        if r.get("ts", "") >= b["KEY_START_TS"]:
            m = machine(b, r["host"]) if r.get("host") else ("pc" if r.get("variant") in cv else "cnc")
            out[m] += c
    return out, total


def own_and_limit(ledger, b, m=None):
    """(this machine's spending since the key, its share). Raises when this machine has no share."""
    m = m or machine(b)
    if m is None:
        raise RuntimeError(f"spending cap: this machine ({row_host()}) has no share of the owner's key (budget.env PC_HOST / CNC_HOST)")
    sp, _ = by_machine(ledger, b)
    return sp[m], share(b, m)


def stop_here(ledger, b):
    """Absolute ledger total at which THIS machine's share is used up (for guards that compare the whole ledger total): the other
    machine's spending already in this ledger is added, so merging its rows never stops this machine early."""
    m = machine(b)
    if m is None:
        raise RuntimeError(f"spending cap: this machine ({row_host()}) has no share of the owner's key")
    sp, total = by_machine(ledger, b)
    return total - sp[m] + share(b, m)


if __name__ == "__main__":
    cmd, ledger = sys.argv[1], sys.argv[2]
    b = load_budget(sys.argv[3] if len(sys.argv) > 3 else None)
    if not b:
        sys.exit("STOP: no budget file with the per-machine shares (keys/budget.env or secrets/budget.env)")
    if cmd == "stop-here":
        print(f"{stop_here(ledger, b):.6f}")
    elif cmd == "own-here":
        o, s = own_and_limit(ledger, b); print(f"{o:.6f} {s:.6f}")
    else:
        sp, total = by_machine(ledger, b)
        print(f"ledger ${total:.4f}; since the key: PC ${sp['pc']:.4f} of ${share(b, 'pc'):.0f}, CNC ${sp['cnc']:.4f} of ${share(b, 'cnc'):.0f}"
              f"; this machine: {machine(b) or 'NO SHARE'} ({row_host()})")
