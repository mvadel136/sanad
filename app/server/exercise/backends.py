"""Model options for the agents, chosen by the orchestrator (owner's decision, 27 Nov 2026; Y.3172: "The MLFO selects and reselects
the ML model based on, e.g., its performance"). Every call returns which option answered and why, and the engine writes it to the ledger.

Options (SANAD_AGENT_MODELS = comma-separated order of preference, default "bedrock,claude,openai,own"):
  bedrock  Claude on Amazon Bedrock EU (PAID, hackathon sandbox credit, until 28 Nov 2026 22:59 UTC): SANAD_BEDROCK_MODEL (default
           eu.anthropic.claude-haiku-5-5); AWS session from ../sanad-run; every call is written to the project's ledger.jsonl so the
           owner's hard stop counts it (27 Nov).
  claude   Anthropic API (PAID). Key: environment variable ANTHROPIC_API_KEY (loaded from the owner's private key file; never written
           by this code). Model: SANAD_CLAUDE_MODEL (default claude-haiku-5-5).
  openai   OpenAI API or any OpenAI-compatible hosted service (PAID). Key: OPENAI_API_KEY; model: SANAD_OPENAI_MODEL (no default: the
           owner chooses); URL: SANAD_OPENAI_URL (default https://api.openai.com/v1).
  own      Our own open model (no key, nothing leaves the server): a llama.cpp server bound to 127.0.0.1 on the national server.
           SANAD_OWN_URL (default http://127.0.0.1:8081/v1), SANAD_OWN_MODEL (label only). Qwen3 thinking is switched off (CPU budget).
  rules    NOT AI: a fixed keyword baseline that asks the adviser the step text and proposes the actions whose words appear in it.
           Used to test the engine and as the baseline the AI agents must beat. Only used when named explicitly.
  replay   NOT a model call: returns the outputs recorded in an earlier run (offline demo); SANAD_REPLAY = path of that run's ledger.
Exports: Orchestrator(order).complete(kind, agent, system, user, max_tokens) -> dict(text, option, model, in, out, cost_usd, latency_s, why)
"""
import hashlib, json, os, re, time, urllib.request, urllib.error

PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-5": (2.0, 10.0),
          "eu.anthropic.claude-haiku-5-5": (0.11, 0.55), "eu.anthropic.claude-sonnet-5-5": (2.2, 11.0)}
PIPE = os.environ.get("SANAD_PIPE") or os.path.expanduser("~/Desktop/ai4good-uae-hackathon/aws-sandbox-2026-11/ocr-test-2026-11-21")


def _price(model, env_var):
    """(in, out) USD per million tokens; a paid call with an unknown price is refused (review 27 Nov: unknown prices counted 0)."""
    if os.environ.get(env_var):
        a, b = os.environ[env_var].split(","); return float(a), float(b)
    if model in PRICES:
        return PRICES[model]
    raise RuntimeError(f"no price known for {model}: set {env_var}=in,out (USD per million tokens) before a paid call")


_LED = {}


def _total_guard():
    """1 Dec: a CUMULATIVE stop over the whole ledger, checked by every paid backend before each call. SANAD_TOTAL_STOP_USD (absolute
    USD) if set; else the batch share of the owner's key from the budget file (spend.py: the PC chat and the CNC batch runs each have
    their own share, so the two ledger copies cannot together pass the plan). No stop configured -> the paid call is REFUSED (review:
    it used to pass silently)."""
    stop = os.environ.get("SANAD_TOTAL_STOP_USD")
    p = os.path.join(PIPE, "ledger.jsonl"); m = os.stat(p).st_mtime
    if not stop:
        import sys
        sys.path.insert(0, PIPE)
        import spend
        b = spend.load_budget()
        if not b:
            raise RuntimeError("spending cap: no cumulative stop configured (SANAD_TOTAL_STOP_USD or keys/budget.env with the shares)")
        if _LED.get("bm") != m:
            _LED["bs"] = spend.stop_here(p, b); _LED["bm"] = m
        stop = _LED["bs"]
    if _LED.get("m") != m:
        _LED["t"] = sum(json.loads(l).get("cost_usd", 0) for l in open(p) if l.strip()); _LED["m"] = m
    if _LED["t"] >= float(stop):
        raise RuntimeError(f"cumulative spending cap reached (ledger ${_LED['t']:.4f} >= ${float(stop):.2f}); SANAD_TOTAL_STOP_USD")


RETRY_HTTP = {429, 500, 502, 503, 504, 529}


def _post(url, payload, headers, timeout=None, tries=5, on_timeout=None):
    """POST JSON. HTTP 429/5xx/529 are retried (Retry-After honoured, at most 60 s per wait); a timeout is NOT retried (the request may
    have been processed and billed). Before 30 Nov there was no retry on the Anthropic/OpenAI paths (Bedrock had botocore's)."""
    timeout = timeout or float(os.environ.get("SANAD_API_TIMEOUT", "300"))
    data = json.dumps(payload).encode()
    retried_timeout = False
    for i in range(tries):
        req = urllib.request.Request(url, data=data, headers={"content-type": "application/json", **headers})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code not in RETRY_HTTP or i == tries - 1:
                raise
            ra = (e.headers.get("retry-after") or "").strip()
            wait = min(float(ra), 60.0) if ra.replace(".", "", 1).isdigit() else min(2.0 * 2 ** i, 30.0)
            print(f"api: HTTP {e.code}, retry {i + 1}/{tries - 1} in {wait:.0f} s", flush=True)
            time.sleep(wait)
        except (TimeoutError, urllib.error.URLError) as e:
            is_timeout = isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError)
            if is_timeout and on_timeout:
                on_timeout()
            if retried_timeout or not is_timeout:
                raise
            retried_timeout = True
            print(f"api: no answer after {timeout:.0f} s, one retry (worst case of the stalled request reserved in the ledger)", flush=True)
    raise AssertionError("unreachable: the last try returns or raises")


def _get(url, headers, timeout=8):
    urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout).read()


class Claude:
    name, paid = "claude", True

    def __init__(self):
        self.model = os.environ.get("SANAD_CLAUDE_MODEL", "claude-haiku-5-5")

    def available(self):
        if not os.environ.get("ANTHROPIC_API_KEY"):
            return False, "no ANTHROPIC_API_KEY in the environment"
        try:
            _get("https://api.anthropic.com/v1/models?limit=1", {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
            return True, "ok"
        except Exception as e:
            return False, type(e).__name__

    def _reserve(self, system, user, mt):
        """Ledger row for a request that got no answer in time (it may still be billed): its whole prompt (~3 characters per token, an
        overestimate for French/Arabic is fine) plus the full output cap, at list price."""
        pin, pout = _price(self.model, "SANAD_CLAUDE_PRICE")
        cost = (len(system) + len(user)) / 3 * pin / 1e6 + mt * pout / 1e6
        with open(os.path.join(PIPE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "exercise-agents-timeout-reserve",
                                "model": self.model, "provider": "anthropic-api", "in": None, "out": None, "cost_usd": round(cost, 6),
                                "note": "request with no answer in time: worst case reserved (it may or may not be billed)"}) + "\n")

    def complete(self, system, user, max_tokens):
        _total_guard()
        mt = max(max_tokens, int(os.environ.get("SANAD_CLAUDE_MAXTOK", "16000")))
        r = _post("https://api.anthropic.com/v1/messages",
                  {"model": self.model, "max_tokens": mt,
                   "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                   "messages": [{"role": "user", "content": user}]},
                  {"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"},
                  on_timeout=lambda: self._reserve(system, user, mt))
        u = r.get("usage", {}); pin, pout = _price(self.model, "SANAD_CLAUDE_PRICE")
        cost = (u.get("input_tokens", 0) * pin + u.get("cache_read_input_tokens", 0) * pin * 0.1
                + u.get("cache_creation_input_tokens", 0) * pin * 1.25 + u.get("output_tokens", 0) * pout) / 1e6
        if "haiku-5-5" in self.model and u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0) > 100000:
            cost *= 5
        with open(os.path.join(PIPE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "exercise-agents", "model": self.model,
                                "provider": "anthropic-api", "in": u.get("input_tokens", 0), "out": u.get("output_tokens", 0),
                                "cost_usd": round(cost, 6), "stop": r.get("stop_reason")}) + "\n")
        return {"text": "".join(b.get("text", "") for b in r.get("content", []) if b.get("type") == "text"), "model": self.model,
                "in": u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                "out": u.get("output_tokens", 0), "cost_usd": round(cost, 6), "stop": r.get("stop_reason")}


class Bedrock:
    name, paid = "bedrock", True

    def __init__(self):
        self.model = os.environ.get("SANAD_BEDROCK_MODEL", "eu.anthropic.claude-haiku-5-5")
        self._c = None

    def available(self):
        if os.environ.get("SANAD_AWS") != "1":
            return False, "no AWS session (run through ../sanad-run)"
        try:
            _price(self.model, "SANAD_BEDROCK_PRICE")
            return True, "ok"
        except RuntimeError as e:
            return False, str(e)

    def complete(self, system, user, max_tokens):
        if getattr(self, "paid", False):
            _total_guard()
        import boto3
        from botocore.config import Config
        if self._c is None:
            self._c = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 4}, read_timeout=300))
        pin, pout = _price(self.model, "SANAD_BEDROCK_PRICE")
        kw = {}
        if os.environ.get("SANAD_BEDROCK_EFFORT") and "anthropic" in self.model:
            kw["additionalModelRequestFields"] = {"output_config": {"effort": os.environ["SANAD_BEDROCK_EFFORT"]}}
        sysblocks = [{"text": system}] + ([{"cachePoint": {"type": "default"}}] if "anthropic" in self.model else [])
        r = self._c.converse(modelId=self.model, system=sysblocks,
                             messages=[{"role": "user", "content": [{"text": user}]}],
                             inferenceConfig={"maxTokens": max(max_tokens, int(os.environ.get("SANAD_BEDROCK_MAXTOK", "8000")))}, **kw)
        u = r["usage"]
        cost = (u["inputTokens"] * pin + u.get("cacheReadInputTokens", 0) * pin * 0.1 + u.get("cacheWriteInputTokens", 0) * pin * 1.25
                + u["outputTokens"] * pout) / 1e6
        with open(os.path.join(PIPE, "ledger.jsonl"), "a") as f:
            f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "variant": "exercise-agents", "model": self.model,
                                "in": u["inputTokens"], "out": u["outputTokens"], "cost_usd": round(cost, 6), "stop": r.get("stopReason")}) + "\n")
        text = "".join(b.get("text", "") for b in r["output"]["message"]["content"] if "text" in b)
        return {"text": text, "model": self.model, "in": u["inputTokens"] + u.get("cacheReadInputTokens", 0) + u.get("cacheWriteInputTokens", 0),
                "out": u["outputTokens"], "cost_usd": round(cost, 6), "stop": r.get("stopReason")}


class OpenAICompatible:
    def __init__(self, name, url, model, key_env, paid, extra=None):
        self.name, self.url, self.model, self.key_env, self.paid, self.extra = name, url.rstrip("/"), model, key_env, paid, extra or {}

    def _hdr(self):
        return {"authorization": f"Bearer {os.environ[self.key_env]}"} if self.key_env else {}

    def available(self):
        if self.key_env and not os.environ.get(self.key_env):
            return False, f"no {self.key_env} in the environment"
        if not self.model:
            return False, "no model name configured"
        try:
            _get(self.url + "/models", self._hdr())
            return True, "ok"
        except Exception as e:
            return False, type(e).__name__

    def complete(self, system, user, max_tokens):
        if getattr(self, "paid", False):
            _total_guard()
        body = {"model": self.model, "max_tokens": max_tokens, "temperature": 0.2,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}], **self.extra}
        r = _post(self.url + "/chat/completions", body, self._hdr(), 1800)
        ch = r["choices"][0]; u = r.get("usage") or {}
        cost = 0.0
        if self.paid:
            pin, pout = _price(self.model, "SANAD_OPENAI_PRICE")
            cost = (u.get("prompt_tokens", 0) * pin + u.get("completion_tokens", 0) * pout) / 1e6
        return {"text": ch["message"].get("content") or "", "model": self.model, "in": u.get("prompt_tokens", 0),
                "out": u.get("completion_tokens", 0), "cost_usd": round(cost, 6)}


class Rules:
    """Keyword baseline, NOT AI (see module docstring). Its outputs follow the same JSON shapes as the agents'."""
    name, paid, model = "rules", False, "keyword-baseline-v1"
    WORDS = {"correct_knowledge_base": r"assistant|base|répon|answer|مساعد", "show_warning_to_users": r"assistant|citizen|citoyen|usager|مواطن",
             "open_incident": r"complain|plainte|incident|شكوى", "preserve_logs": r"log|journal|سجل", "notify_authority": r"données|data|بيانات",
             "request_information": r"complain|plainte|شكوى|signal", "open_investigation": r"complain|plainte|irrégul|شكوى",
             "open_inspection": r"check|vérif|contrôl|responsab|تحقق", "request_documents": r"check|vérif|contrôl|تحقق",
             "open_control": r"données|data|بيانات", "confirm_official_text": r"édition|edition|arabe|arabic|عرب|نسخ",
             "report_data_location": r"pays|country|abroad|étranger|خارج"}

    def available(self):
        return True, "always (not AI)"

    def complete(self, system, user, max_tokens):
        kind = re.search(r"\[TASK:(\w+)\]", user).group(1)
        inbox = user.split("[INBOX]", 1)[-1].split("[/INBOX]", 1)[0] if "[INBOX]" in user else user
        if kind == "questions":
            items = [x for x in inbox.strip().split("\n- ") if x.strip()]
            first = re.sub(r"\s+", " ", items[-1] if items else inbox).strip()
            first = re.sub(r"^-?\s*step \w+ \([^)]*\), from [A-Z_]+:\s*", "", first)
            first = re.sub(r"^(step \d+ \([^)]*\):\s*)?(SIMULATED\.?|SIMULÉ\.?|محاكاة\.?)\s*", "", first, flags=re.I)
            return {"text": json.dumps({"questions": [first[:300]]}, ensure_ascii=False), "model": self.model, "in": 0, "out": 0, "cost_usd": 0.0}
        if kind == "adviser":
            ids = re.findall(r"\[EVIDENCE ([^\]]+)\]", user)[:2]
            return {"text": "Textes trouvés: " + ", ".join(f"[{i}]" for i in ids), "model": self.model, "in": 0, "out": 0, "cost_usd": 0.0}
        may = json.loads(re.search(r"\[MAY\](.*?)\[/MAY\]", user, re.S).group(1))
        ev = re.findall(r"\[EVIDENCE ([^\]]+)\]", user)
        acts = [{"action": a, "target": "", "reason": "keyword match", "legal_basis": ev[:1]} for a in may
                if a in self.WORDS and re.search(self.WORDS[a], inbox, re.I)][:3]
        out = {"verdict": "act" if acts else "monitor", "assessment": "Keyword baseline (not AI).",
               "claims": [{"claim": "Relevant text found by the adviser.", "cites": ev[:1]}] if ev else [],
               "actions": acts, "gaps": [], "messages": [], "assumptions": [], "uncertainty": "high"}
        return {"text": json.dumps(out, ensure_ascii=False), "model": self.model, "in": 0, "out": 0, "cost_usd": 0.0}


class Replay:
    name, paid, model = "replay", False, "recorded"

    def __init__(self):
        self.rec = {}
        p = os.environ.get("SANAD_REPLAY")
        if p and os.path.exists(p):
            for l in open(p, encoding="utf-8"):
                r = json.loads(l)
                if r.get("operation") == "chat" and r["payload"].get("key"):
                    self.rec[r["payload"]["key"]] = r["payload"]

    def available(self):
        return (bool(self.rec), "ok" if self.rec else "no recorded run (SANAD_REPLAY)")

    def complete(self, system, user, max_tokens, key=None):
        p = self.rec.get(key)
        if not p:
            raise KeyError("this call was not recorded in the replayed run")
        return {"text": p["output"], "model": f"replay of {p.get('model')}", "in": 0, "out": 0, "cost_usd": 0.0}


def make(name):
    if name == "claude":
        return Claude()
    if name == "bedrock":
        return Bedrock()
    if name == "openai":
        return OpenAICompatible("openai", os.environ.get("SANAD_OPENAI_URL", "https://api.openai.com/v1"), os.environ.get("SANAD_OPENAI_MODEL"),
                                "OPENAI_API_KEY", True)
    if name == "own":
        return OpenAICompatible("own", os.environ.get("SANAD_OWN_URL", "http://127.0.0.1:8081/v1"), os.environ.get("SANAD_OWN_MODEL", "qwen3-8b"),
                                None, False, {"chat_template_kwargs": {"enable_thinking": False}, "response_format": {"type": "json_object"}})
    if name == "rules":
        return Rules()
    if name == "replay":
        return Replay()
    raise ValueError(f"unknown model option {name}")


class Orchestrator:
    """Picks the first available option in the order given; on a failed call, marks that option down for 5 minutes and falls back to
    the next one. Every answer says which option produced it and why (selection reasons go to the ledger)."""

    def __init__(self, order=None, spent=0.0):
        self.order = [x.strip() for x in (order or os.environ.get("SANAD_AGENT_MODELS", "bedrock,claude,openai,own")).split(",") if x.strip()]
        self.opts = {n: make(n) for n in self.order}
        self.down, self.checked = {}, {}
        self.spent, self.stop_usd = float(spent or 0.0), float(os.environ.get("SANAD_EXERCISE_STOP_USD", "2"))

    def status(self):
        out = []
        for n in self.order:
            if n not in self.checked or time.time() - self.checked[n][2] > 300:
                ok, why = self.opts[n].available(); self.checked[n] = (ok, why, time.time())
            ok, why, _ = self.checked[n]
            out.append({"option": n, "available": ok and self.down.get(n, 0) < time.time(), "why": why,
                        "paid": getattr(self.opts[n], "paid", False), "model": getattr(self.opts[n], "model", None)})
        return out

    def complete(self, system, user, max_tokens=1500, key=None):
        if self.spent >= self.stop_usd:
            raise RuntimeError(f"spending cap of this run reached (${self.spent:.4f} of ${self.stop_usd}); SANAD_EXERCISE_STOP_USD")
        tried = []
        for st in self.status():
            n = st["option"]
            if not st["available"]:
                tried.append(f"{n}: {st['why'] if st['why'] != 'ok' else 'down after a failed call'}"); continue
            t0 = time.time()
            try:
                r = self.opts[n].complete(system, user, max_tokens, key=key) if n == "replay" else self.opts[n].complete(system, user, max_tokens)
                r.update(option=n, latency_s=round(time.time() - t0, 1), why="; ".join(tried + [f"{n}: chosen (first available)"]),
                         key=key)
                self.spent += r.get("cost_usd") or 0
                return r
            except Exception as e:
                if "spending cap" in str(e):
                    raise
                self.down[n] = time.time() + 300
                tried.append(f"{n}: call failed ({type(e).__name__}), fallback")
        raise RuntimeError("no model option available: " + "; ".join(tried))


def call_key(*parts):
    """Stable key of one model call (run-independent), so a recorded run can be replayed call by call."""
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:24]
