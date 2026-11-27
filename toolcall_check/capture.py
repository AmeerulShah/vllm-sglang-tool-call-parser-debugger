"""Get the model's raw output (special tokens kept) from a server response.

Easiest: toolcall-check --server http://host:8000 --request failing_request.json  (sends it once, decodes on
the server). Offline: save a response to a request sent with "return_token_ids": true and run
toolcall-check --parser X --response resp.json --tokenizer <model>.
"""
from __future__ import annotations


def token_ids_from_response(resp):
    """The output token ids of the first choice, from a chat completion response (or a bare list)."""
    if isinstance(resp, list) and all(isinstance(x, int) for x in resp):
        return resp
    choice = (resp.get("choices") or [{}])[0]
    for key in ("token_ids", "response_token_ids", "output_token_ids", "output_ids"):
        ids = choice.get(key) or resp.get(key)
        if ids:
            return ids[0] if ids and isinstance(ids[0], list) else ids
    raise ValueError('no token ids in this response: send the request with "return_token_ids": true')


def raw_output_from_response(resp, tokenizer_name, tokenizer=None):
    ids = token_ids_from_response(resp)
    if tokenizer is None:
        if not tokenizer_name:
            raise SystemExit("--response needs --tokenizer <the model's Hugging Face id or local path>")
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(tokenizer_name)
    return tokenizer.decode(ids, skip_special_tokens=False)


# --- Live capture: ask the user's own server for the raw output -------------------------------------------

def _http(url, payload=None, api_key=None, timeout=600):
    import json as _j
    import urllib.request
    req = urllib.request.Request(url, data=None if payload is None else _j.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {api_key}"} if api_key else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return _j.loads(r.read().decode())


def _try(url, payload=None, api_key=None):
    try:
        return _http(url, payload, api_key, timeout=30)
    except Exception:
        return None


def server_info(base, api_key=None):
    """Engine, version, parsers and model of a running vLLM or SGLang server (whatever it exposes)."""
    base = base.rstrip("/").removesuffix("/v1")
    info = {"base": base, "engine": None, "version": None, "parser": None, "reasoning_parser": None, "model": None}
    mi = _try(base + "/model_info", api_key=api_key)
    if isinstance(mi, dict) and "tool_call_parser" in mi:  # SGLang
        si = _try(base + "/server_info", api_key=api_key) or _try(base + "/get_server_info", api_key=api_key) or {}
        info.update(engine="sglang", version=si.get("version"), parser=mi.get("tool_call_parser"),
                    reasoning_parser=mi.get("reasoning_parser"))
    else:
        v = _try(base + "/version", api_key=api_key)
        if isinstance(v, dict) and "version" in v:
            info.update(engine="vllm", version=v["version"])
    models = _try(base + "/v1/models", api_key=api_key)
    if isinstance(models, dict) and models.get("data"):
        info["model"] = models["data"][0].get("id")
    return info


def capture(base, request, api_key=None, model=None):
    """Send the request once, non-streaming, asking for the output token ids; decode them on the server
    with special tokens kept. Returns (raw_text, server_response)."""
    base = base.rstrip("/").removesuffix("/v1")
    req = dict(request)
    req.pop("stream_options", None)
    req.update(stream=False, return_token_ids=True)
    if model and not req.get("model"):
        req["model"] = model
    resp = _http(base + "/v1/chat/completions", req, api_key)
    try:
        ids = token_ids_from_response(resp)
    except ValueError:
        raise SystemExit("The server returned no token ids. vLLM 0.10.2+ and SGLang 0.5.17+ return them for "
                         '"return_token_ids": true. On older versions, save the raw output and use --output.')
    d = _http(base + "/detokenize", {"model": req.get("model"), "tokens": ids, "skip_special_tokens": False}, api_key)
    return d.get("prompt", d.get("text")), resp


def prompt_state(base, prompt_ids, model=None, api_key=None):
    """How the rendered prompt leaves the thinking: "open" (the template opened <think>), "closed" (it wrote
    <think></think>, i.e. thinking off), or None. Read from the end of the prompt ids the server reports."""
    import re
    if not prompt_ids:
        return None
    try:
        tail = detokenize(base.rstrip("/").removesuffix("/v1"), list(prompt_ids)[-16:], model, api_key) or ""
    except Exception:
        return None
    tail = tail.rstrip()
    if re.search(r"</think>$", tail):
        return "closed"
    if re.search(r"<think>$", tail):
        return "open"
    return None


def server_result(resp):
    """What the server returned to the client (non-streaming), in the shape the diagnosis uses."""
    msg = ((resp.get("choices") or [{}])[0]).get("message") or {}
    calls = [{"name": (c.get("function") or {}).get("name"), "arguments": (c.get("function") or {}).get("arguments"),
              "id": c.get("id")} for c in msg.get("tool_calls") or []]
    return {"content": msg.get("content"), "reasoning": msg.get("reasoning_content") or msg.get("reasoning"),
            "calls": calls, "finish_reason": ((resp.get("choices") or [{}])[0]).get("finish_reason"),
            "reasoning_fields": sorted(k for k in ("reasoning", "reasoning_content") if msg.get(k)),
            "prompt_token_ids": resp.get("prompt_token_ids")}


def _sse(url, payload, api_key=None, timeout=600):
    import json as _j
    import urllib.request
    req = urllib.request.Request(url, data=_j.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", "Accept": "text/event-stream",
                                          **({"Authorization": f"Bearer {api_key}"} if api_key else {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        for line in r:
            line = line.decode().strip()
            if line.startswith("data:") and line[5:].strip() not in ("", "[DONE]"):
                yield _j.loads(line[5:])


def capture_stream(base, request, api_key=None, model=None, token_ids=True):
    """Send the request streaming, as the client does. Returns what the client received and, where the
    server sends them (vLLM), the token ids of every delta: the server's exact delta boundaries."""
    base = base.rstrip("/").removesuffix("/v1")
    req = dict(request, stream=True)
    if token_ids:
        req["return_token_ids"] = True
    if model and not req.get("model"):
        req["model"] = model
    content, reasoning, calls, chunk_ids, finish, fields, prompt_ids = "", "", [], [], None, set(), None
    counts = {}
    for ev in _sse(base + "/v1/chat/completions", req, api_key):
        prompt_ids = prompt_ids or ev.get("prompt_token_ids")
        for ch in ev.get("choices") or []:
            if ch.get("index", 0) != 0:
                continue
            if ch.get("token_ids"):
                chunk_ids.append(list(ch["token_ids"]))
            finish = ch.get("finish_reason") or finish
            d = ch.get("delta") or {}
            content += d.get("content") or ""
            reasoning += d.get("reasoning_content") or d.get("reasoning") or ""
            fields |= {k for k in ("reasoning", "reasoning_content") if d.get(k)}
            for tc in d.get("tool_calls") or []:
                i = tc.get("index", len(calls))
                while len(calls) <= i:
                    calls.append({"name": None, "arguments": "", "id": None})
                seen = counts.setdefault(i, {"ids": 0, "type": False, "first_id": None})
                if seen["first_id"] is None:
                    seen["first_id"] = bool(tc.get("id"))
                seen["ids"] += bool(tc.get("id"))
                seen["type"] |= tc.get("type") == "function"
                calls[i]["id"] = calls[i]["id"] or tc.get("id")
                f = tc.get("function") or {}
                calls[i]["name"] = (calls[i]["name"] or "") + f["name"] if f.get("name") else calls[i]["name"]  # clients concatenate, as the openai SDK does
                calls[i]["arguments"] += f.get("arguments") or ""
    problems = []  # the same per-call checks the replay keeps
    for i, c in sorted(counts.items()):
        if c["ids"] > 1:
            problems.append(f"call {i}: id sent {c['ids']} times")
        elif c["ids"] == 0:
            problems.append(f"call {i}: no id sent")
        elif not c["first_id"]:
            problems.append(f"call {i}: id missing from the call's first delta")
        if not c["type"]:
            problems.append(f'call {i}: type "function" never sent')
    return ({"content": content or None, "reasoning": reasoning or None, "calls": calls, "finish_reason": finish,
             "reasoning_fields": sorted(fields), "prompt_token_ids": prompt_ids, "problems": problems}, chunk_ids)


def detokenize(base, ids, model=None, api_key=None):
    base = base.rstrip("/").removesuffix("/v1")
    d = _http(base + "/detokenize", {"model": model, "tokens": ids, "skip_special_tokens": False}, api_key)
    return d.get("prompt", d.get("text"))


def delta_texts(base, chunk_ids, model=None, api_key=None):
    """The raw text of each delta, special tokens kept. Decoded cumulatively, as the server's incremental
    detokenizer does, so a character split across deltas lands where the server put it."""
    out, ids, prev = [], [], ""
    for c in chunk_ids:
        ids += c
        cur = detokenize(base, ids, model, api_key)
        if cur.endswith("�"):  # incomplete UTF-8: the server holds these bytes back too
            out.append("")
            continue
        out.append(cur[len(prev):])
        prev = cur
    return [t for t in out if t]


def stop_hold(request):
    """vLLM holds back the last len(longest stop string) - 1 characters of the text until the end of the
    stream, so each delta's text lags its token ids (the output processor's stop-string buffer)."""
    stops = request.get("stop") or []
    stops = [stops] if isinstance(stops, str) else [x for x in stops if x]
    if not stops or request.get("include_stop_str_in_output"):
        return 0
    return max(map(len, stops)) - 1


def held_texts(chunks, hold):
    """The delta texts the server's parser saw, given each delta's full text and the stop-string hold."""
    out, full, sent = [], "", 0
    for i, c in enumerate(chunks):
        full += c
        upto = len(full) if i == len(chunks) - 1 else max(sent, len(full) - hold)
        out.append(full[sent:upto])
        sent = upto
    return out

