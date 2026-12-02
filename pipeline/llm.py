"""One door to the language model for every Sanad answer (plan step F2, 25 Nov 2026).
The pipeline (retrieval, status engine, number check, trace) stays the same whatever answers; only this file knows the provider.
Providers, chosen with SANAD_LLM (default "bedrock"):
  bedrock    Claude on Amazon Bedrock eu-central-1 (hackathon sandbox, until 28 Nov 2026), via boto3 converse
  anthropic  Claude on the Anthropic API (needs ANTHROPIC_API_KEY in the environment; never written to disk by this code)
  openai     any OpenAI-compatible server: a local llama.cpp server on the CNC (SANAD_LLM_URL=http://127.0.0.1:8081/v1),
             or a hosted one (SANAD_LLM_URL + SANAD_LLM_KEY_ENV = name of the variable holding the key)
SANAD_LLM_MODEL overrides the model name; SANAD_LLM_PRICE="in,out" (USD per million tokens) for the ledger.
complete(system, user, max_tokens) -> {"text", "in", "out", "cost_usd", "model", "stop", "latency_s"}
"""
import json, os, time, urllib.request, urllib.error

PRICES = {"eu.anthropic.claude-sonnet-5-5": (2.2, 11.0), "eu.anthropic.claude-haiku-5-5": (0.11, 0.55),
          "claude-sonnet-5-5": (2.0, 10.0), "claude-haiku-5-5": (0.10, 0.50)}
_B = {}


def provider():
    return os.environ.get("SANAD_LLM", "bedrock")


def model_name():
    d = {"bedrock": "eu.anthropic.claude-sonnet-5-5", "anthropic": "claude-sonnet-5-5", "openai": "local"}
    return os.environ.get("SANAD_LLM_MODEL", d.get(provider(), "local"))


def _price(m):
    if os.environ.get("SANAD_LLM_PRICE"):
        a, b = os.environ["SANAD_LLM_PRICE"].split(","); return float(a), float(b)
    if m in PRICES:
        return PRICES[m]
    if provider() in ("bedrock", "anthropic"):
        raise RuntimeError(f"no price known for {m}: set SANAD_LLM_PRICE=in,out (USD per million tokens) before a paid call")
    return (0.0, 0.0)


def probe(timeout=8):
    """Free check that the provider answers with the current credentials (no tokens billed): Bedrock -> STS get_caller_identity;
    Anthropic -> GET /v1/models; OpenAI-compatible -> GET <url>/models. Returns (ok, reason). Used by /api/chat/status (26 Nov: the
    sandbox login ended at 01:29 UTC while the status still said "available" because only the credentials file was checked)."""
    p = provider()
    try:
        if p == "bedrock":
            import boto3
            from botocore.config import Config
            boto3.client("sts", region_name="eu-central-1", config=Config(connect_timeout=timeout, read_timeout=timeout, retries={"max_attempts": 1})).get_caller_identity()
        elif p == "anthropic":
            req = urllib.request.Request("https://api.anthropic.com/v1/models?limit=1", headers={"x-api-key": os.environ["ANTHROPIC_API_KEY"], "anthropic-version": "2023-06-01"})
            urllib.request.urlopen(req, timeout=timeout).read()
        elif p == "openai":
            kv = os.environ.get("SANAD_LLM_KEY_ENV")
            req = urllib.request.Request(os.environ.get("SANAD_LLM_URL", "http://127.0.0.1:8081/v1").rstrip("/") + "/models",
                                         headers={"authorization": f"Bearer {os.environ[kv]}"} if kv else {})
            urllib.request.urlopen(req, timeout=timeout).read()
        else:
            return False, f"unknown provider {p}"
        return True, "ok"
    except Exception as e:
        return False, type(e).__name__ + (": ExpiredToken" if "ExpiredToken" in str(e) else "")


RETRY_HTTP = {429, 500, 502, 503, 504, 529}


def _post(url, payload, headers, timeout=300, tries=5):
    """POST JSON. HTTP 429/5xx/529 are retried (Retry-After honoured, at most 60 s per wait); a timeout is NOT retried (the request may
    have been processed and billed). Before 30 Nov there was no retry on the Anthropic/OpenAI paths (Bedrock had botocore's)."""
    data = json.dumps(payload).encode()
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
    raise AssertionError("unreachable: the last try returns or raises")


def _reserve(m, system, user, max_tokens, pin, pout):
    """1 Dec (review pass 2): a request with no answer in time may still be billed: its worst case (whole prompt at ~3 characters per
    token + the full output cap) is written to the ledger so the spending guards count it."""
    cost = (len(system) + len(user)) / 3 * pin / 1e6 + max_tokens * pout / 1e6
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "ledger.jsonl"), "a") as f:
        f.write(json.dumps({"host": __import__("socket").gethostname(), "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                            "variant": "llm-timeout-reserve", "model": m, "in": None, "out": None, "cost_usd": round(cost, 6),
                            "note": "request with no answer in time: worst case reserved (it may or may not be billed)"}) + "\n")


def complete(system, user, max_tokens=3000, model=None):
    p, m = provider(), (model or model_name()); t0 = time.time()
    if p == "bedrock":
        if "c" not in _B:
            import boto3
            from botocore.config import Config
            _B["c"] = boto3.client("bedrock-runtime", region_name="eu-central-1", config=Config(retries={"max_attempts": 3}, read_timeout=300))
        if m not in PRICES and not os.environ.get("SANAD_LLM_PRICE"):
            raise RuntimeError(f"no price known for {m}: set SANAD_LLM_PRICE=in,out (USD per million tokens) before a paid call")
        claude = "anthropic" in m
        kw = {"additionalModelRequestFields": {"output_config": {"effort": os.environ["SANAD_LLM_EFFORT"]}}} if claude and os.environ.get("SANAD_LLM_EFFORT") else {}
        r = _B["c"].converse(modelId=m, system=[{"text": system}] + ([{"cachePoint": {"type": "default"}}] if claude else []),
                             messages=[{"role": "user", "content": [{"text": user}]}], inferenceConfig={"maxTokens": max_tokens}, **kw)
        u = r["usage"]; text = "".join(b.get("text", "") for b in r["output"]["message"]["content"])
        tin, tout, stop = u["inputTokens"] + u.get("cacheReadInputTokens", 0) + u.get("cacheWriteInputTokens", 0), u["outputTokens"], r.get("stopReason")
        pin, pout = _price(m)
        cost = (u["inputTokens"] * pin + u.get("cacheReadInputTokens", 0) * pin * 0.1 + u.get("cacheWriteInputTokens", 0) * pin * 1.25 + tout * pout) / 1e6
    elif p == "anthropic":
        key = os.environ["ANTHROPIC_API_KEY"]
        pin, pout = _price(m)
        try:
            r = _post("https://api.anthropic.com/v1/messages",
                      {"model": m, "max_tokens": max_tokens, "system": [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                       "messages": [{"role": "user", "content": user}]},
                      {"x-api-key": key, "anthropic-version": "2023-06-01"})
        except (TimeoutError, urllib.error.URLError) as e:
            if isinstance(e, TimeoutError) or isinstance(getattr(e, "reason", None), TimeoutError):
                _reserve(m, system, user, max_tokens, pin, pout)
            raise
        text = "".join(b.get("text", "") for b in r["content"] if b.get("type") == "text"); u = r["usage"]
        tin, tout, stop = u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0), u.get("output_tokens", 0), r.get("stop_reason")
        cost = (u.get("input_tokens", 0) * pin + u.get("cache_read_input_tokens", 0) * pin * 0.1 + u.get("cache_creation_input_tokens", 0) * pin * 1.25 + tout * pout) / 1e6
        if "haiku-5-5" in m and tin > 100000:
            cost *= 5
    elif p == "openai":
        url = os.environ.get("SANAD_LLM_URL", "http://127.0.0.1:8081/v1").rstrip("/") + "/chat/completions"
        kv = os.environ.get("SANAD_LLM_KEY_ENV"); hdr = {"authorization": f"Bearer {os.environ[kv]}"} if kv else {}
        r = _post(url, {"model": m, "max_tokens": max_tokens, "temperature": 0.2,
                        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}, hdr, timeout=900)
        ch = r["choices"][0]; text = ch["message"].get("content") or ""; u = r.get("usage") or {}
        tin, tout, stop = u.get("prompt_tokens", 0), u.get("completion_tokens", 0), ch.get("finish_reason")
        pin, pout = _price(m); cost = (tin * pin + tout * pout) / 1e6
    else:
        raise ValueError(f"unknown SANAD_LLM provider: {p}")
    return {"text": text, "in": tin, "out": tout, "cost_usd": round(cost, 6), "model": f"{p}:{m}", "stop": stop, "latency_s": round(time.time() - t0, 1)}
