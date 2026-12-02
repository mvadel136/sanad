"""Policy node of the exercise (Y.3172 "P": policies applied to the model's output), enforced in code, not in prompts.
Reuses the LexCivis guard (mandate, order rules, human gate) and adds the citation gate.

Every proposed ACTION gets one status:
  BLOCKED_MANDATE  the action is not in the institution's `may` list (institutions.yaml)
  BLOCKED_ORDER    a coordination rule requires another action first (rules R1, R2)
  AWAITING_HUMAN   allowed, but it has public or legal effect: a named human must approve it (rule R3; A2A state input-required)
  ALLOWED          allowed and internal
Every CLAIM and every legal basis gets one citation status (rule R4):
  VERIFIED              the cited id (act_id#article) is in the evidence this agent received, and the text is in force on the step date
  NOT_IN_FORCE_ON_DATE  received, but repealed / not yet signed / not yet published on the step date, and the claim does not say so
  NOT_RECEIVED          the id is not in any evidence this agent received (an invented or remembered citation)
  UNCITED               a legal claim with no citation
Exports: Guard(cfg).review_actions(agent, actions, done) ; Guard.check_citations(items, evidence, sim_date) ; citation_ok(status)
"""
import re

NOT_IN_FORCE = ("repealed", "not_yet_published", "not_yet_signed", "superseded")
_ARDIA = re.compile(r"[\u064B-\u0652\u0670\u0640]")
SAYS = {
    "not_yet_published": re.compile(
        r"(?:pas|non|jamais)\s+(?:encore\s+)?(?:été\s+)?publi|n['’]\w+\s+(?:pas\s+)?(?:encore\s+)?(?:été\s+)?publi|non[- ]publi|"
        r"avant\s+(?:sa|leur)?\s*publication|pas\s+(?:encore\s+)?(?:entré|en\s+vigueur|opposable|applicable)|"
        r"not\s+(?:yet\s+)?(?:been\s+)?published|unpublished|before\s+(?:its\s+)?publication|not\s+(?:yet\s+)?(?:in\s+force|applicable|enforceable)|"
        r"(?:had|has)\s+not\s+(?:yet\s+)?(?:entered|come)\s+into\s+force|"
        r"لم\s*ي?نشر|لم\s+يتم\s+نشر|غير\s+منشور|قبل\s+نشر|لم\s+يدخل\s+حيز|غير\s+نافذ", re.I),
    "not_yet_signed": re.compile(r"pas\s+(?:encore\s+)?(?:été\s+)?sign|not\s+(?:yet\s+)?(?:been\s+)?signed|لم\s+يوقع|لم\s+يصدر|"
                                 r"n['’]existait\s+pas|did\s+not\s+(?:yet\s+)?exist", re.I),
    "repealed": re.compile(r"(?:a\s+été|est|était|été)\s+abrog|(?:was|has\s+been|is)\s+repealed|\brepealed\s+by|abrogé(?:e|s|es)?\s+par|"
                           r"n['’](?:est|était)\s+plus\s+en\s+vigueur|no\s+longer\s+in\s+force|ملغى|ملغي|أُ?لغي|تم\s+إلغاء|لم\s+يعد\s+(?:ساري|نافذ)", re.I),
    "superseded": re.compile(r"supersed|replaced\s+by|remplac[ée]\w*\s+par|(?:a\s+été|est|était)\s+abrog|(?:was|has\s+been|is)\s+repealed|"
                             r"n['’](?:est|était)\s+plus\s+en\s+vigueur|no\s+longer\s+in\s+force|ancien\s+d[ée]cret|former\s+decree|earlier\s+decree|"
                             r"حل\s+محله|ألغي|لم\s+يعد\s+(?:ساري|نافذ)", re.I),
}


_NEG = re.compile(r"(?:\bpas\b|\bjamais\b|\bnot\b|\bnever\b|\bn['’]|لم|ليس|غير)\s*(?:\S+\s+){0,3}$", re.I)


def says_not_in_force(status, text):
    t = _ARDIA.sub("", str(text or ""))
    pat = SAYS.get(status)
    if not pat:
        return False
    for m in pat.finditer(t):
        if status in ("repealed", "superseded") and _NEG.search(t[max(0, m.start() - 30):m.start()]):
            continue
        return True
    return False


class Guard:
    def __init__(self, cfg):
        self.inst = cfg["institutions"]
        self.rules = {r["id"]: r for r in cfg["coordination"]}
        self.human_gate = set(self.rules["R3"]["human_gate"])

    def review_actions(self, agent, actions, done):
        """actions: [{"action", "target", "reason", "legal_basis"}]; done: action names already accepted in this step (any agent),
        updated in place. Returns the actions with "status" and "rule"."""
        may = set(self.inst.get(agent, {}).get("may", []))
        out = []
        prereq = set()
        for rid in ("R1", "R2"):
            if self.rules.get(rid):
                prereq |= set(self.rules[rid]["needs_first"]["any_of"])
        acts = [a for a in (actions or []) if isinstance(a, dict)]
        order = sorted(range(len(acts)), key=lambda i: 0 if str(acts[i].get("action", "")).strip() in prereq else 1)
        res = {}
        for i in order:
            a = acts[i]
            if not isinstance(a, dict):
                continue
            name = str(a.get("action", "")).strip()
            r = dict(a, action=name)
            r1, r2 = self.rules.get("R1"), self.rules.get("R2")
            unreceived = [c["id"] for c in (a.get("citations") or []) if c.get("status") == "NOT_RECEIVED"]
            if name not in may:
                r["status"], r["rule"] = "BLOCKED_MANDATE", f"'{name}' is outside the mandate of {agent}"
            elif unreceived and not [c for c in (a.get("citations") or []) if c.get("status") == "VERIFIED"]:
                r["status"], r["rule"] = "BLOCKED_BASIS", f"legal basis never received from the adviser: {', '.join(unreceived)[:120]}"
            elif name in COERCIVE and (a.get("citations") or []) and all(c.get("status") == "NOT_IN_FORCE_ON_DATE" for c in a["citations"]):
                r["status"], r["rule"] = "BLOCKED_BASIS", "every legal basis cited is not in force on the step date"
            elif r1 and name in r1["needs_first"]["actions"] and not (done & set(r1["needs_first"]["any_of"])):
                r["status"], r["rule"] = "BLOCKED_ORDER", r1["rule"]
            elif r2 and name in r2["needs_first"]["actions"] and done.get_flag("editions_disagree") \
                    and not (done & set(r2["needs_first"]["any_of"])):
                r["status"], r["rule"] = "BLOCKED_ORDER", r2["rule"]
            elif name in self.human_gate:
                r["status"], r["rule"] = "AWAITING_HUMAN", self.rules["R3"]["rule"]
            else:
                r["status"], r["rule"] = "ALLOWED", ""
            if r["status"] in ("ALLOWED", "AWAITING_HUMAN"):
                done.add(name)
            res[i] = r
        return [res[i] for i in range(len(acts))]

    @staticmethod
    def check_citations(items, evidence, text_key):
        """items: claims ({"claim", "cites"}) or actions ({"reason", "legal_basis"}); evidence: {id: evidence item with "status_on_date"}.
        Adds "citations": [{"id", "status"}] to each item and returns the counts."""
        n = {"VERIFIED": 0, "NOT_IN_FORCE_ON_DATE": 0, "NOT_RECEIVED": 0, "UNCITED": 0, "STATUS_UNKNOWN": 0}
        key = "cites" if text_key == "claim" else "legal_basis"
        for it in items or []:
            if not isinstance(it, dict):
                continue
            ids = [str(x).strip() for x in (it.get(key) or []) if str(x).strip()]
            res = []
            for cid in ids:
                key_found = cid if cid in evidence else _norm_id(cid)
                ev = evidence.get(key_found)
                if not ev:
                    base = re.sub(r"~\d+$", "", _norm_id(cid))
                    key_found = next((k for k in evidence if re.sub(r"~\d+$", "", k) == base), None)
                    ev = evidence.get(key_found) if key_found else None
                if not ev and not re.match(r"^[a-z]{2}:", base, re.I):
                    hits = [k for k in evidence if re.sub(r"~\d+$", "", k)[3:] == base]
                    key_found = hits[0] if len(hits) == 1 else None
                    ev = evidence.get(key_found) if key_found else None
                sod = (ev or {}).get("status_on_date")
                if not ev:
                    st, key_found = "NOT_RECEIVED", None
                elif sod in NOT_IN_FORCE and not says_not_in_force(sod, it.get(text_key, "")):
                    st = "NOT_IN_FORCE_ON_DATE"
                elif sod in (None, "unknown"):
                    st = "STATUS_UNKNOWN"
                else:
                    st = "VERIFIED"
                res.append({"id": cid, "key": key_found, "status": st}); n[st] += 1
            if not ids and text_key == "claim":
                res.append({"id": None, "status": "UNCITED"}); n["UNCITED"] += 1
            it["citations"] = res
        return n


COERCIVE = {"impose_sanction", "publish_sanction", "order_suspension_of_processing", "order_deletion", "issue_formal_notice", "refer_to_prosecutor",
            "set_transfer_conditions", "open_control", "issue_opinion", "issue_inspection_report_draft", "suspend_vendor_access"}


def _norm_id(cid):
    """'fr:arrêté:84-2018 art. 2', '[FR:loi:20-2017#article 18]', 'fr:loi:20-2017, art. 18', 'fr:loi:48-2011#295 bis' ->
    'fr:arrêté:84-2018#2', 'fr:loi:20-2017#18', 'fr:loi:48-2011#295' (review 27 Nov: these forms were counted as not received)."""
    c = str(cid or "").strip().strip("[]()«»\"' ")
    m = re.match(r"^([a-z]{2}):([^#\s,]+?)\s*(?:#|,|\s)\s*(?:art(?:icle)?\.?\s*)?(\d+)(?:\s*(?:bis|ter|quater|nouveau|\(nouveau\)))?\s*(~\d+)?\s*$", c, re.I)
    if m:
        return f"{m.group(1).lower()}:{m.group(2)}#{m.group(3)}{m.group(4) or ''}"
    m = re.match(r"^([a-z]{2}):(\S+)$", c, re.I)
    return f"{m.group(1).lower()}:{m.group(2)}" if m else c


class Done(set):
    """Action names accepted in a step, plus flags set by the scenario (e.g. editions_disagree for rule R2)."""
    def __init__(self, flags=()):
        super().__init__(); self.flags = set(flags)

    def get_flag(self, f):
        return f in self.flags
