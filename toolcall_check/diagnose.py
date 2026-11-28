"""Check one real model output: is the parser at fault, is the output malformed, or does another parser fit?

    toolcall-check --engine vllm --parser hermes --output raw.txt [--tools tools.json]

The raw output must keep special tokens (e.g. from the server log, or a non-streaming request with
"skip_special_tokens": false). Without --tools, tools are inferred from the call names found.
"""
from __future__ import annotations

import json
import re

from .chunking import STRATEGIES
from .formats import FORMATS
from .minimize import describe, minimize
from .runner import _safe, configure as _configure_fmt
from . import faketok

# Special tokens seen in the user's output beyond the parser's own markers (<think>, <|im_start|>, …):
# they must stay single tokens, and ChatML-style <|…|> tokens are "special" (dropped by skip_special_tokens).
_EXTRA = {"markers": [], "skipped": []}


def _detect_extra(text):
    import re
    found = set(re.findall(r"<\|[A-Za-z_]+\|>", text))
    if "<think>" in text or "</think>" in text:  # both exist in the vocabulary; reasoning parsers look both up
        found.update(("<think>", "</think>"))
    _EXTRA["markers"] = sorted(found)
    _EXTRA["skipped"] = sorted(t for t in found if t.startswith("<|"))


def configure(fmt):
    from .formats import SKIPPED
    _configure_fmt(fmt)
    base = SKIPPED.get(fmt, []) if fmt in SKIPPED else []
    if base is None:  # every marker special for this family
        return
    faketok.set_skipped(list(base) + [t for t in _EXTRA["skipped"] if t not in FORMATS[fmt][1]])


def _markers(fmt):
    return list(FORMATS[fmt][1]) + [m for m in _EXTRA["markers"] if m not in FORMATS[fmt][1]]


def _tools_for(names):
    return [{"type": "function", "function": {"name": n, "parameters": {"type": "object", "properties": {}}}}
            for n in sorted(set(names)) if n]


def _norm(s):
    return " ".join((s or "").split())


def _same(ref, got):
    """Differences a client would see between the non-streaming answer and a streamed one."""
    errs = list(got.get("problems", []))
    if len(ref["calls"]) != len(got["calls"]):
        errs.append(f"{len(got['calls'])} tool call(s) streamed, {len(ref['calls'])} without streaming")
    for i, (r, g) in enumerate(zip(ref["calls"], got["calls"])):
        if r["name"] != g["name"]:
            errs.append(f"call {i}: name {g['name']!r} streamed, {r['name']!r} without streaming")
        try:
            ra = json.loads(r["arguments"] or "{}")
        except json.JSONDecodeError:
            ra = r["arguments"]
        try:
            ga = json.loads(g["arguments"] or "{}")
        except json.JSONDecodeError:
            errs.append(f"call {i}: streamed arguments are not valid JSON: {g['arguments']!r}")
            continue
        if ga != ra:
            errs.append(f"call {i}: streamed arguments {json.dumps(ga, ensure_ascii=False)} differ from "
                        f"{json.dumps(ra, ensure_ascii=False) if not isinstance(ra, str) else ra}")
    if _norm(ref["content"]) != _norm(got["content"]):
        errs.append(f"streamed text {got['content']!r} differs from {ref['content']!r}")
    return errs


def _leaks(markers, result):
    return [m for m in markers if m in (result.get("content") or "") and len(m) > 2]


def _plausible(got):
    """A real call: identifier-like name and JSON-object arguments."""
    import re
    if not got or not got["calls"]:
        return False
    for c in got["calls"]:
        if not c["name"] or not re.fullmatch(r"[A-Za-z_][\w.\-]{0,63}", c["name"]):
            return False
        try:
            if not isinstance(json.loads(c["arguments"] or "{}"), dict):
                return False
        except json.JSONDecodeError:
            return False
    return True


_NAME_PATTERNS = [
    r'"name"\s*:\s*"([A-Za-z_][\w.\-]*)"',          # Hermes, Llama 3 JSON, Mistral pre-v11
    r'<function=([A-Za-z_][\w.\-]*)>',                # Qwen3-Coder
    r'<invoke name="([A-Za-z_][\w.\-]*)"',            # MiniMax
    r'call:([A-Za-z_][\w.\-]*)\{',                    # Gemma 4
    r'<｜tool▁sep｜>([A-Za-z_][\w.\-]*)',             # DeepSeek V3 ("function<sep>name")
    r'<｜tool▁call▁begin｜>([A-Za-z_][\w.\-]*)<｜tool▁sep｜>',  # DeepSeek V3.1
    r'functions\.([A-Za-z_][\w.\-]*):\d+',            # Kimi K2
    r'<tool_call>\s*([A-Za-z_][\w.\-]*)\s*<arg_key>',  # GLM
    r'<tool_call>([A-Za-z_][\w.\-]*)\s*</tool_call>',  # GLM, no arguments
    r'\[TOOL_CALLS\]([A-Za-z_][\w.\-]*)',             # Mistral v11
    r'[\[,]\s*([A-Za-z_][\w.]*)\(',                    # pythonic
    r'(?:<function_calls>|\n)\s*([A-Za-z_][\w.]*)\(',     # Olmo 3
]


def candidate_names(text):
    import re
    names = set()
    for p in _NAME_PATTERNS:
        names.update(re.findall(p, text))
    return names - {"function"}


def recognize(engine, text, tools=None):
    """Run the output through every supported parser without streaming; which ones find calls?

    Without user tools, a first pass collects the call names any parser sees; the second pass declares
    them as tools, since some parsers only return calls to declared tools."""
    def one_pass(t):
        out = {}
        for fmt in FORMATS:
            if engine.supports(fmt):
                configure(fmt)
                out[fmt] = _safe(engine.run_nonstream, engine.parser_name(fmt), _markers(fmt), text, t)
        return out
    if tools:
        return one_pass(tools), tools
    # Servers only parse calls when the request declares tools, so declare every name that could be one.
    t = _tools_for(candidate_names(text)) or None  # servers reject an empty tools list
    return one_pass(t), t


def _missing_marker(engine, text, tools, only=None):
    """Does putting a format's start marker in front make some parser read a call?"""
    starts = {"mistral_pre_v11": "[TOOL_CALLS] ", "llama3_json": "<|python_tag|>"}
    for fmt, (_, own) in FORMATS.items():
        if (only and fmt != only) or not engine.supports(fmt) or not own:
            continue
        markers = _markers(fmt)
        m = starts.get(fmt, own[0])
        if text.lstrip().startswith(m.strip()):
            continue
        configure(fmt)
        got, _ = _safe(engine.run_nonstream, engine.parser_name(fmt), markers, m + text, tools)
        if _plausible(got):
            return fmt, m.strip()
    return None


def diagnose(engine, fmt, text, tools=None):
    """Returns a dict with a verdict, advice and the evidence behind them."""
    from .reference import read
    _detect_extra(text)
    if getattr(engine, "OPTS", {}).get("reasoning_parser"):  # reasoning parsers look up both think tokens
        _EXTRA["markers"] = sorted(set(_EXTRA["markers"]) | {"<think>", "</think>"})
    markers = _markers(fmt)
    name = engine.parser_name(fmt)
    user_tools = tools
    found, tools = recognize(engine, text, tools)
    configure(fmt)
    ns, crash = found.get(fmt, (None, "parser not supported by this engine"))
    alt = sorted((f for f, (g, c) in found.items() if f != fmt and _plausible(g)),
                 key=lambda f: -sum(text.count(m) for m in FORMATS[f][1]))
    r = {"parser": name, "format": fmt, "non_streaming": ns, "crash": crash, "streaming": [], "verdict": "",
         "advice": [], "other_parsers_that_find_calls": alt, "expected": None}
    if crash:
        r["verdict"] = (f"The {name} parser hangs on this output without streaming: {str(crash).split(' (hang)')[0].replace('crash: Timeout: ', '')}. "
                        f"A worker stuck like this blocks other requests too." if "Timeout" in str(crash) else
                        f"The {name} parser crashes on this output without streaming: {crash}")
        r["advice"].append("Report it upstream with this report attached; it holds your output.")
        return r

    exp = expected(engine, fmt, text, tools)
    r["expected"] = exp
    if exp is None:
        return _legacy_diagnose(engine, fmt, text, tools, found, r)

    if exp.get("calls_in_thinking"):
        wrote = ", ".join(f"`{c['name']}`" for c in exp["calls_in_thinking"])
        rpn = engine.OPTS["reasoning_parser"]
        r["verdict"] = (f"The model wrote a tool call ({wrote}) inside its thinking and never closed the thinking with "
                        f"</think>, so the {rpn} reasoning parser returns all of it as reasoning_content and no tool call "
                        f"reaches the client. The server follows the model's format here: the cause is the model or the "
                        f"chat template, not the {name} parser.")
        r["advice"] += ["Use the model's official chat template: thinking has to end with </think> before a tool call.",
                        "For tool-calling turns, try turning thinking off (`chat_template_kwargs: {\"enable_thinking\": "
                        "false}`), and check that `max_tokens` doesn't cut the thinking short."]
        return r

    family = {m for m in FORMATS[fmt][1] if len(m) > 2}
    same_family = [a for a in alt if family & {m for m in FORMATS[a][1] if len(m) > 2}]
    other_family = [a for a in alt if a not in same_family]

    # 0a. A call without its start marker: neither reading finds a call, but adding the marker makes one.
    if not exp["calls"] and not ns["calls"]:
        own_marker = _missing_marker(engine, text, tools, only=fmt)
        if own_marker:
            _, marker = own_marker
            r["verdict"] = (f"The output holds a tool call without its start marker `{marker}`, so the {name} parser "
                            f"returns it as text. The marker was stripped before parsing, or the model skipped it.")
            r["advice"] += ["If you copied this from an API response, get the raw output again (`--response` with "
                            "`\"return_token_ids\": true`) and check that instead.",
                            f"If `{marker}` is in the raw output, the server strips it: send "
                            f"`\"skip_special_tokens\": false` with tool requests.",
                            "If the model skips it, use the model's official chat template, or "
                            "`tool_choice: \"required\"`."]
            return r

    # 0. Wrong parser: by an independent reading, the calls are in another format, and its parser reads them.
    if not exp["calls"]:
        for a in alt:
            ra = read(a, text, tools)
            if ra and ra["calls"] and not (family and any(m in text for m in family)
                                           and a in same_family and read(fmt, text, tools)["calls"]):
                b_ = engine.parser_name(a)
                wrote = ", ".join(f"`{c['name']}`" for c in ra["calls"])
                r["verdict"] = (f"This output is in {b_}'s format, not {name}'s: the model called {wrote}, and "
                                + (f"the {name} parser returns no tool call." if not ns["calls"] else
                                   f"the {name} parser is not built for it: it picks up the call without "
                                   f"streaming here, but that is not reliable."))
                r["advice"].append(f"Serve with `--tool-call-parser {b_}`, or use a chat template that makes the "
                                   f"model write {name}'s format.")
                r["expected"] = {**expected(engine, a, text, tools), "format": a}
                return r

    # 1. The parser returns no call although the model wrote one.
    if exp["calls"] and not ns["calls"]:
        own_marker = _missing_marker(engine, text, tools, only=fmt)
        wrote = ", ".join(f"`{c['name']}`" for c in exp["calls"])
        if other_family and not (family & set(re.findall("|".join(map(re.escape, family)) or "$^", text))):
            b_ = engine.parser_name(other_family[0])
            r["verdict"] = (f"This output is in {b_}'s format, not {name}'s, so the {name} parser finds no tool call "
                            f"(the model called {wrote}).")
            r["advice"].append(f"Serve with `--tool-call-parser {b_}`, or use a chat template that makes the model "
                               f"write {name}'s format.")
        elif own_marker:
            _, marker = own_marker
            r["verdict"] = (f"The model called {wrote} but the output has no start marker `{marker}`, so the {name} "
                            f"parser returns no tool call. The marker was stripped before parsing, or the model "
                            f"skipped it.")
            r["advice"] += [f"If `{marker}` is in the raw output but not in what you pasted, the server strips it: "
                            f"send `\"skip_special_tokens\": false` with tool requests.",
                            "If the model skips it, report it upstream: the parser could accept a call without "
                            "its start marker. Meanwhile `tool_choice: \"required\"` or the official chat "
                            "template make the marker more reliable."]
        else:
            stray = [t for t in _EXTRA["skipped"] if any(t in blk for blk in _call_blocks(fmt, text))]
            r["verdict"] = (f"The model called {wrote}, but the {name} parser returns no tool call"
                            + (", and the client receives an empty message" if not _norm(ns["content"]) else
                               ", only text")
                            + "." + (f" A stray special token {', '.join(f'`{t}`' for t in stray)} sits inside "
                                     f"the call." if stray else ""))
            r["advice"].append("toolcall-check reads the call (see Expected below), so the parser is stricter than "
                               "the model's output. Report it upstream with this report.")
            if same_family:
                r["advice"].append(f"Workaround: `--tool-call-parser {engine.parser_name(same_family[0])}` reads this "
                                   f"output.")
        _stream_checks(engine, fmt, name, markers, text, tools, exp, ns, r)
        _add_stream_verdict(r, ns_ok=False)
        return r

    # 2. Compare what the parser returns with what the model wrote, without and with streaming.
    ns_diff = compare_expected(exp, ns, user_tools or tools)
    r["non_streaming_vs_output"] = ns_diff
    _stream_checks(engine, fmt, name, markers, text, tools, exp, ns, r)
    verdicts = []
    if ns_diff:
        verdicts.append(f"Without streaming, the {name} parser gets this output wrong: " + "; ".join(ns_diff[:2])
                        + (f" (+{len(ns_diff) - 2} more in the report)" if len(ns_diff) > 2 else "") + ".")
    if verdicts or r["streaming"]:
        r["verdict"] = " ".join(verdicts)
        _add_stream_verdict(r, ns_ok=not ns_diff)
        r["advice"].append("Report it upstream with this report: it holds your output, the expected result and "
                           "the minimal deltas.")
    else:
        r["verdict"] = (f"The {name} parser handles this output correctly, with and without streaming, under all "
                        f"{len(STRATEGIES)} delta splits.")
        if not exp["calls"] and not exp.get("quoted"):
            r["verdict"] += (" The model wrote no tool call here, only thinking." if exp.get("reasoning") and
                             not _norm(exp.get("content")) else " The model wrote no tool call here, only text.")
            r["advice"].append("If you expected a tool call, the cause is the prompt, the chat template or the "
                               "model: check that the template renders your tools, or try `tool_choice: \"required\"`.")
        else:
            r["advice"].append("If your client still sees a problem, look at the request (tool_choice, chat "
                               "template) or the client, not the parser.")
    return r


def expected(engine, fmt, text, tools):
    """What a correct server returns for this output: calls, content and (if a reasoning parser is set) reasoning."""
    from .reference import read
    opts = getattr(engine, "OPTS", {})
    rp = opts.get("reasoning_parser")
    thinking, body = None, text
    if rp and "</think>" not in text and (text.lstrip().startswith("<think>") or opts.get("prompt_think")):
        # The thinking never ends: everything is reasoning, including any tool call written inside it.
        thinking = text.replace("<think>", "", 1)
        inside = read(fmt, thinking, tools)
        if rp and "append_think" in rp:
            return {"calls": [], "content": text, "reasoning": "", "quoted": 0,
                    "calls_in_thinking": inside["calls"] if inside else []}
        return {"calls": [], "content": "", "reasoning": thinking, "quoted": 0,
                "calls_in_thinking": inside["calls"] if inside else []}
    if rp and "</think>" in text:
        thinking, body = text.split("</think>", 1)
        thinking = thinking.replace("<think>", "")
    ref = read(fmt, body, tools)
    if ref is None:
        return None
    content, reasoning = ref["content"], thinking
    if rp and "append_think" in rp and thinking is not None:
        content, reasoning = f"<think>{thinking}</think>" + content, ""
    return {"calls": ref["calls"], "content": content, "reasoning": reasoning, "quoted": ref["quoted"]}


def _call_blocks(fmt, text):
    block = _BLOCKS.get(fmt)
    return re.findall(block, text, flags=re.S) if block else []


def _coerce(args, types):
    out = {}
    for k, v in (args or {}).items():
        t = types.get(k)
        if isinstance(v, str) and t in ("integer", "number", "boolean", "object", "array"):
            try:
                v = json.loads(v)
            except (json.JSONDecodeError, ValueError):
                pass
        out[k] = v
    return out


_PY_TYPES = {"array": list, "object": dict, "integer": int, "number": (int, float), "boolean": bool}
_A = {"array": "an array", "object": "an object", "integer": "a number", "number": "a number", "boolean": "true/false"}


def compare_expected(exp, got, tools):
    """Plain-language differences between what the model wrote and what the client receives."""
    from .reference import _types
    issues = []
    want, have = exp["calls"], got.get("calls") or []
    if len(have) != len(want):
        extra = [c["name"] for c in have if c["name"] not in [w["name"] for w in want]]
        missing = [w["name"] for w in want if w["name"] not in [c["name"] for c in have]]
        if exp.get("quoted") and len(have) > len(want):
            issues.append("it turns tool-call markup that the model quoted (in a code fence or backticks) into a "
                          "real tool call")
        count = f"{len(want)} written, {len(have)} returned"
        names = lambda xs: ", ".join(f"`{m}`" for m in xs)  # noqa: E731
        if missing and not extra:
            msg = (f"the call{'s' if len(missing) > 1 else ''} to {names(missing)} "
                   f"{'are' if len(missing) > 1 else 'is'} lost ({count})")
        elif extra and not missing:
            msg = f"an extra call to {names(extra)} that the model did not write ({count})"
        else:
            msg = f"{len(want)} tool call(s) written, {len(have)} returned"
            if missing:
                msg += " (lost: " + names(missing) + ")"
            if extra:
                msg += " (not written by the model as a call: " + names(extra) + ")"
        issues.append(msg)
    for i, (w, h) in enumerate(zip(want, have)):
        if h["name"] != w["name"]:
            issues.append(f"call {i} is named `{h['name']}`, the model wrote `{w['name']}`")
            continue
        if not (h.get("arguments") or "").strip():
            issues.append(f"call {i} (`{w['name']}`) comes back with empty arguments instead of `{{}}`, which "
                          f"clients can't parse as JSON")
            continue
        try:
            dup = []
            ga = json.loads(h["arguments"] or "{}", object_pairs_hook=lambda kv: (
                dup.extend(k for k, n in __import__("collections").Counter(k for k, _ in kv).items() if n > 1)
                or dict(kv)))
        except json.JSONDecodeError:
            issues.append(f"call {i} (`{w['name']}`) arguments are not valid JSON: {h['arguments'][:80]!r}")
            continue
        if dup:
            issues.append(f"call {i} (`{w['name']}`) arguments repeat the key(s) " + ", ".join(f"`{k}`" for k in dup)
                          + " (duplicate JSON members; strict clients reject them)")
        types = _types(tools, w["name"])
        if _coerce(ga, types) != _coerce(w["args"], types):
            lost = [k for k in w["args"] if k not in ga]
            if lost:
                issues.append(f"call {i} (`{w['name']}`) is missing parameter(s) " + ", ".join(f"`{k}`" for k in lost))
            else:
                issues.append(f"call {i} (`{w['name']}`) arguments are {json.dumps(ga, ensure_ascii=False)[:120]}, "
                              f"the model wrote {json.dumps(w['args'], ensure_ascii=False)[:120]}")
    if tools:
        offered = {(t.get("function", t)).get("name") for t in tools}
        stray = [c["name"] for c in have if c["name"] not in offered]
        if stray:
            issues.append("returned call(s) to tool(s) not in the request: " + ", ".join(f"`{n}`" for n in stray))
        for c in have:
            f = next((t.get("function", t) for t in tools if (t.get("function", t)).get("name") == c["name"]), None)
            req = ((f or {}).get("parameters") or {}).get("required") or []
            try:
                a = json.loads(c["arguments"] or "{}")
            except json.JSONDecodeError:
                continue
            miss = [k for k in req if k not in a]
            if miss:
                issues.append(f"`{c['name']}` is returned without its required parameter(s) "
                              + ", ".join(f"`{k}`" for k in miss))
            props = ((f or {}).get("parameters") or {}).get("properties") or {}
            wrote = next((w["args"] for w in want if w["name"] == c["name"]), {}) or {}
            for k, v in (a.items() if isinstance(a, dict) else []):
                t = (props.get(k) or {}).get("type")
                if not isinstance(v, str) or t not in _PY_TYPES or isinstance(wrote.get(k), str):
                    continue  # a string the model itself wrote as a string is the model's choice
                try:
                    inner = json.loads(v)
                except (json.JSONDecodeError, ValueError):
                    continue
                if isinstance(inner, _PY_TYPES[t]) and not (t in ("integer", "number") and isinstance(inner, bool)):
                    issues.append(f"`{c['name']}` argument `{k}` comes back as a string ({v[:40]!r}), but the tool's "
                                  f"schema says {t}: clients get text where they expect {_A[t]}")
    if _norm(got.get("content")) != _norm(exp["content"]):
        if _norm(exp["content"]) and _norm(exp["content"]) not in _norm(got.get("content")):
            issues.append(f"your text {_norm(exp['content'])[:80]!r} is not returned as content "
                          f"(content: {_norm(got.get('content'))[:60]!r})")
        elif _norm(got.get("content")):
            issues.append(f"extra text returned as content: {_norm(got.get('content'))[:80]!r}")
    if exp.get("reasoning") is not None and _norm(got.get("reasoning")) != _norm(exp["reasoning"]):
        a, b = _norm(got.get("reasoning")), _norm(exp["reasoning"])
        k = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
        if k > 40 and a and b.startswith(a):  # the same start: say what is missing at the end
            issues.append(f"the end of the thinking is cut: reasoning_content stops at '…{a[-30:]}', the model wrote "
                          f"'…{b[max(0, k - 30):][:60]}'")
        elif k > 40:  # the same start: show where they part
            issues.append(f"reasoning_content is '…{a[k - 20:][:50]}', the model's thinking was '…{b[k - 20:][:50]}'")
        else:
            issues.append(f"reasoning_content is {a[:60]!r}, the model's thinking was {b[:60]!r}")
    issues = list(dict.fromkeys(issues))
    if exp.get("quoted") and any(i.startswith("it turns tool-call markup") for i in issues):
        # The quoted markup explains the extra call and the missing text; don't list them as separate problems.
        issues = [i for i in issues if not (" written, " in i or i.startswith("your text")
                                            or i.startswith("returned call(s) to tool(s) not in"))]
    return issues


def shape_issues(got):
    """Streaming-protocol problems a client trips on, from the per-call counts the replay or the capture kept."""
    out = []
    for p in (got or {}).get("problems") or []:
        m = re.match(r"call (\d+): id sent (\d+) times", p)
        if m:
            out.append(f"call {m.group(1)}'s `id` is repeated in {m.group(2)} deltas (it should come once): clients "
                       f"join the copies into a wrong id, or start a new call for each copy (name null)")
        elif re.match(r"call \d+: no id sent", p):
            out.append(p.replace(": no id sent", " streams without an `id`"))
        elif "id missing from the call's first delta" in p:
            out.append(p.replace(": id missing from the call's first delta", "'s first delta has no `id`"))
        elif 'type "function" never sent' in p:
            out.append(p.replace(': type "function" never sent', ' never sends `type: "function"`'))
    return out


def _stream_checks(engine, fmt, name, markers, text, tools, exp, ns, r):
    """Every delta split: does the streamed result match what the model wrote?"""
    bad = {}
    ns_diff = compare_expected(exp, ns, tools)
    n_correct = 0
    for s_ in STRATEGIES:
        got, crash = _safe(engine.run_stream, name, markers, text, tools, s_)
        errs = [crash] if crash else compare_expected(exp, got, tools) + shape_issues(got)
        n_correct += not errs
        if errs and errs != ns_diff:
            bad.setdefault(errs[0][:40], (s_, errs, [], got))[2].append(s_.__name__)
    r["stream_correct_splits"] = n_correct
    for key, (s_, errs, splits, got) in bad.items():
        groups = s_(engine.pieces(markers, text), set(markers))
        if "one_token" not in splits:
            def fails(gs, key=key):
                g2, crash = _safe(engine.run_stream, name, markers, text, tools, lambda p, m: gs)
                e = [crash] if crash else compare_expected(exp, g2, tools) + shape_issues(g2)
                return bool(e) and e != ns_diff and e[0][:40] == key
            groups = minimize(fails, groups)
            got, crash = _safe(engine.run_stream, name, markers, text, tools, lambda p, m: groups)
            errs = [crash] if crash else compare_expected(exp, got, tools) + shape_issues(got)
        r["streaming"].append({"errors": errs, "splits_failed": splits, "splits_total": len(STRATEGIES),
                               "one_token_ok": "one_token" not in splits,
                               "shared": describe(groups) if "one_token" not in splits else [],
                               "deltas": ["".join(g) for g in groups], "matches_output": not errs,
                               "vs_output": errs})


def _add_stream_verdict(r, ns_ok):
    if not ns_ok and r.get("stream_correct_splits") == len(STRATEGIES):
        r["verdict"] += " Streaming returns it correctly."
        r["advice"].insert(0, "Workaround now: stream these requests (`\"stream\": true`); streaming returns the "
                              "right result.")
        r["streaming"] = []
        return
    if not r["streaming"]:
        if r["verdict"] and not ns_ok:
            r["verdict"] += " Streaming gives the same wrong result."
        return
    multi_only = all(x["one_token_ok"] for x in r["streaming"])
    when = ", when several tokens share a delta," if multi_only else ", at any delta size,"
    errs = list(dict.fromkeys(e for x in r["streaming"] for e in x["errors"]))
    ns_diff = r.get("non_streaming_vs_output") or []
    new = [e for e in errs if not any(e[:30] == n[:30] for n in ns_diff)]
    if not ns_ok and not new:
        r["verdict"] += " Streaming gets it wrong the same way."
    else:
        r["verdict"] = (r["verdict"] + " " if r["verdict"] else "") + \
            (f"With streaming{when} the {r['parser']} parser gets it wrong" + (" too" if not ns_ok else "") + ": "
             + "; ".join(new[:2]) + (f" (+{len(new) - 2} more in the report)" if len(new) > 2 else "") + ".")
    if ns_ok:
        r["advice"].insert(0, "Workaround now: `\"stream\": false` for tool-calling requests (non-streaming returns "
                              "the right result).")
        if multi_only:
            r["advice"].insert(1, "Or keep streaming with one token per delta: `--stream-interval 1`, no "
                                  "speculative decoding or MTP, no `--async-scheduling`.")


def _legacy_diagnose(engine, fmt, text, tools, found, r):
    """Heuristic verdict for formats the reference reader can't read independently (Gemma 4)."""
    markers = _markers(fmt)
    name = engine.parser_name(fmt)
    ns, crash = r["non_streaming"], r["crash"]
    alt = r["other_parsers_that_find_calls"]

    if crash:
        r["verdict"] = (f"The {name} parser hangs on this output without streaming: {str(crash).split(' (hang)')[0].replace('crash: Timeout: ', '')}. "
                        f"A worker stuck like this blocks other requests too." if "Timeout" in str(crash) else
                        f"The {name} parser crashes on this output without streaming: {crash}")
        r["advice"].append("Report it upstream with this output attached (`toolcall-check` wrote it to the report).")
        return r
    leaked = _leaks(FORMATS[fmt][1], ns)
    own_marker = _missing_marker(engine, text, tools, only=fmt) if not ns["calls"] else None
    if not ns["calls"]:
        if own_marker:
            alt = []  # the user's own parser reads it once its marker is back: that is the answer
        if alt:
            best = alt[0]
            r["verdict"] = (f"The {name} parser finds no tool call in this output, but {', '.join(engine.parser_name(a) for a in alt)} "
                            f"does: the output is in another model family's format.")
            r["advice"].append(f"Serve with `--tool-call-parser {engine.parser_name(best)}` (or a chat template that "
                               f"makes the model write {name}'s format).")
        elif own_marker or _missing_marker(engine, text, tools):
            fmt2, marker = own_marker or _missing_marker(engine, text, tools)
            same = fmt2 == fmt or engine.parser_name(fmt2) == name
            r["verdict"] = (f"The output holds a tool call without its start marker `{marker}`"
                            + ("" if same else f" (with it, the {engine.parser_name(fmt2)} parser reads the call)")
                            + ". The marker was stripped before parsing, or the model never wrote it.")
            r["advice"].append("If you copied this from an API response, get the raw output again with "
                               "`\"skip_special_tokens\": false` and run toolcall-check on that.")
            r["advice"].append(f"If `{marker}` is there in the raw output, the server is stripping it: send "
                               f"`\"skip_special_tokens\": false` with tool requests.")
            r["advice"].append("If the model never writes it, use the model's official chat template "
                               "(`--chat-template`), or `tool_choice: \"required\"`.")
            if not same:
                r["advice"].append(f"This is {engine.parser_name(fmt2)}'s format: serve with "
                                   f"`--tool-call-parser {engine.parser_name(fmt2)}`.")
        elif leaked:
            r["verdict"] = (f"The output contains {name}'s markers ({', '.join(leaked)}) but the parser could not read "
                            f"the call inside them: the model wrote a malformed call, or the parser rejects it.")
            r["advice"].append("Compare the call with the format in `toolcall-check --list --show-format`; if it is "
                               "valid, report the parser; if not, it is a model or chat-template problem.")
        else:
            r["verdict"] = "No parser finds a tool call in this output: the model answered in plain text."
            r["advice"].append("This is a model or prompt issue, not the server's parser.")
        return r

    # Independent checks against the raw output: text outside the calls, and parameters it names.
    ns_raw = raw_issues(fmt, text, ns)
    # Does streaming give the same answer as non-streaming under every split?
    bad = {}
    for s_ in STRATEGIES:
        got, crash = _safe(engine.run_stream, name, markers, text, tools, s_)
        errs = [crash] if crash else _same(ns, got)
        if errs:
            k = _diff_kind(errs[0])
            bad.setdefault(k, (s_, errs, [], got))[2].append(s_.__name__)
    for key, (s_, errs, splits, got) in bad.items():
        groups = s_(engine.pieces(markers, text), set(markers))
        if "one_token" not in splits:
            def fails(gs, key=key):
                g2, crash = _safe(engine.run_stream, name, markers, text, tools, lambda p, m: gs)
                e = [crash] if crash else _same(ns, g2)
                return bool(e) and _diff_kind(e[0]) == key
            groups = minimize(fails, groups)
            got, crash = _safe(engine.run_stream, name, markers, text, tools, lambda p, m: groups)
            errs = [crash] if crash else _same(ns, got)
        st_raw = raw_issues(fmt, text, got) if got else ["crash"]
        r["streaming"].append({"errors": errs, "splits_failed": splits, "splits_total": len(STRATEGIES),
                               "one_token_ok": "one_token" not in splits,
                               "shared": describe(groups) if "one_token" not in splits else [],
                               "deltas": ["".join(g) for g in groups],
                               "matches_output": not st_raw, "vs_output": st_raw})
    r["non_streaming_vs_output"] = ns_raw
    bad_json = []
    for i, c in enumerate(ns["calls"]):
        try:
            json.loads(c["arguments"] or "{}")
        except json.JSONDecodeError:
            bad_json.append(i)

    verdicts = []
    own_present = any(m in text for m in markers if len(m) > 2)
    better = [f for f in alt if any(m in text for m in FORMATS[f][1] if len(m) > 2)]
    if markers and not own_present and better:
        b_ = engine.parser_name(better[0])
        verdicts.append(f"This output is in {b_}'s format, not {name}'s.")
        r["advice"].append(f"Serve with `--tool-call-parser {b_}`.")
    if ns_raw:
        verdicts.append(f"Without streaming, the {name} parser loses part of your output: " + "; ".join(ns_raw) + ".")
    if r["streaming"]:
        multi_only = all(x["one_token_ok"] for x in r["streaming"])
        when = " when several tokens share a delta" if multi_only else ", even one token at a time"
        if ns_raw and all(x["matches_output"] for x in r["streaming"]):
            verdicts.append(f"Streaming gets it right{when.replace(' when', ' except when') if False else ''}.")
        else:
            lost = sorted({e for x in r["streaming"] for e in x["vs_output"]}) or \
                sorted({x["errors"][0] for x in r["streaming"]})
            verdicts.append(f"Streaming changes the result{when}" + (": " + "; ".join(lost) if lost else "") + ".")
        r["advice"].append("Workaround now: `\"stream\": false` for tool-calling requests"
                           + (" (non-streaming is the correct one here)." if not ns_raw else "."))
        if multi_only:
            r["advice"].append("Or keep streaming with one token per delta: `--stream-interval 1`, no speculative "
                               "decoding / MTP, and no `--async-scheduling`.")
    if ns_raw and not r["streaming"]:
        verdicts.append("Streaming loses the same part.")
    if ns_raw and r["streaming"] and all(x["matches_output"] for x in r["streaming"]):
        r["advice"] = ["Workaround now: use streaming for these requests; it returns your output intact."]
    if bad_json:
        verdicts.append(f"Call(s) {bad_json} come back with arguments that are not valid JSON.")
    if leaked and not ns_raw:
        verdicts.append(f"Markup the parser could not read is left in the text ({', '.join(leaked)}): "
                        f"part of the output is a malformed call, or the parser rejects it.")
    if verdicts:
        r["verdict"] = " ".join(verdicts)
        r["advice"].append("Report it upstream with this report: it holds your output and the minimal deltas.")
    else:
        r["verdict"] = (f"The {name} parser handles this output correctly, with and without streaming, under all "
                        f"{len(STRATEGIES)} delta splits.")
        r["advice"].append("If your client still sees a problem, look at the request (tool_choice, chat template) "
                           "or the client, not the parser.")
    return r


def _diff_kind(e):
    for k in ("crash", "tool call(s)", "name", "not valid JSON", "arguments", "text"):
        if k in e:
            return k
    return "other"


# Tool-call blocks per format, to find the text the model wrote outside its calls.
_BLOCKS = {
    "hermes": r"<tool_call>.*?</tool_call>", "qwen25": r"<tool_call>.*?</tool_call>",
    "qwen3_coder": r"<tool_call>.*?</tool_call>",
    "qwen3_xml": r"<tool_call>.*?</tool_call>",
    "glm45": r"<tool_call>.*?</tool_call>", "glm47": r"<tool_call>.*?</tool_call>",
    "deepseek_v3": r"<｜tool▁calls▁begin｜>.*?<｜tool▁calls▁end｜>", "deepseek_v31": r"<｜tool▁calls▁begin｜>.*?<｜tool▁calls▁end｜>",
    "kimi_k2": r"<\|tool_calls_section_begin\|>.*?<\|tool_calls_section_end\|>",
    "minimax_m2": r"<minimax:tool_call>.*?</minimax:tool_call>", "gemma4": r"<\|tool_call>.*?<tool_call\|>",
}
_PARAMS = [r"<parameter=([A-Za-z_][\w.\-]*)>", r"<arg_key>([^<]+)</arg_key>", r'<parameter name="([^"]+)">']


def raw_issues(fmt, text, result):
    """What the parser's result is missing compared with the raw output itself."""
    import re
    out = []
    if not result:
        return out
    block = _BLOCKS.get(fmt)
    if "</think>" in text and result.get("reasoning") is not None:
        think = text.split("</think>", 1)[0].replace("<think>", "")
        if _norm(think) and _norm(think) not in _norm(result.get("reasoning")):
            out.append(f"your thinking {_norm(think)[:60]!r} is missing from reasoning_content")
        text = text.split("</think>", 1)[1]
    if block:
        outside = _norm(re.sub(block, " ", text, flags=re.S))
        if outside and outside not in _norm(result.get("content")):
            out.append(f"your text {outside[:80]!r} is missing from the content")
        named = []
        for p in _PARAMS:
            named += re.findall(p, text)
        got_keys = set()
        for c in result.get("calls", []):
            try:
                a = json.loads(c["arguments"] or "{}")
                if isinstance(a, dict):
                    got_keys |= set(a)
            except json.JSONDecodeError:
                pass
        missing = [n for n in dict.fromkeys(named) if n not in got_keys and re.fullmatch(r"[A-Za-z_][\w.\-]*", n)]
        if missing and result.get("calls"):
            out.append("parameter(s) " + ", ".join(f"`{m}`" for m in missing) + " in your output are missing from the arguments")
        n_blocks = len(re.findall(block, text, flags=re.S))
        if fmt in ("hermes", "qwen3_coder", "qwen3_xml", "glm45", "glm47") and len(result.get("calls", [])) < n_blocks:
            out.append(f"{n_blocks} tool-call block(s) in your output, {len(result.get('calls', []))} call(s) returned")
    return out


def to_markdown(engine_name, version, r, text):
    """The report a user attaches upstream: verdict, the model's output, expected vs returned, and how to rerun."""
    ns = r["non_streaming"] or {}
    exp = r.get("expected")

    def js(x):
        return ["```json", json.dumps(x, ensure_ascii=False, indent=1), "```", ""]

    L = [f"# Tool-call parsing: {engine_name} {version}, `--tool-call-parser {r['parser']}`", "",
         f"**{r['verdict']}**", ""]
    for c in r.get("causes") or []:
        L += [("Note: " if c.get("note") else "Why: ") + c["why"], ""]
    if r.get("contract"):
        L += ["The server broke the request's tool-call contract:", ""] + [f"- {c}" for c in r["contract"]] + [""]
    if r["advice"]:
        L += ["What to do:", ""] + [f"- {a}" for a in r["advice"]] + [""]
    L += ["## The model's raw output", "", "Decoded with special tokens kept:", "```text", text, "```", ""]
    if exp:
        L += ["## What the model wrote (expected result)", ""] + js(
            {"content": exp.get("content"), "tool_calls": exp["calls"],
             **({"reasoning": exp["reasoning"]} if exp.get("reasoning") is not None else {})})
    for key, title in (("server_returned", "What the server returned (non-streaming)"),
                       ("server_streamed", "What the server streamed (as the client assembled it)")):
        if r.get(key) is not None:
            diff = r.get(key.replace("returned", "vs_output").replace("streamed", "streamed_vs_output")) or []
            L += [f"## {title}", ""] + js(r[key]) + [
                "Matches the expected result." if not diff else "Differs: " + "; ".join(diff) + ".", ""]
    if r.get("exact_deltas"):
        x = r["exact_deltas"]
        L += [f"## Replay with the server's own {len(x['deltas'])} deltas", "",
              ("Correct." if not x["diff"] else "Same parser, same deltas: " + "; ".join(x["diff"]) + "."), "",
              "Deltas as the server sent them:"] + js(x["deltas"])
    L += ["## Replay without streaming", ""] + js({"content": ns.get("content"), "tool_calls": ns.get("calls")})
    for i, st in enumerate(r["streaming"], 1):
        L += [f"## Streaming failure {i}", "",
              f"Fails in {len(st['splits_failed'])} of {st['splits_total']} delta splits"
              + ("" if st["one_token_ok"] else ", including one token per delta") + ": " + "; ".join(st["errors"]) + ".",
              ""]
        if st["shared"]:
            L += ["Triggered when these arrive in one delta: " + ", ".join(f"`{x}`" for x in st["shared"]), ""]
        L += ["Minimal deltas (the server calls the parser once per delta):"] + js(st["deltas"])
    if r["other_parsers_that_find_calls"]:
        L += ["Other parsers that find tool calls in this output: "
              + ", ".join(f"`{p}`" for p in r["other_parsers_that_find_calls"]), ""]
    L += ["## Reproduce", "", "Save the raw output above as `raw.txt`, then:", "```bash",
          f"pip install {engine_name}=={version} toolcall-check   # no GPU needed",
          f"toolcall-check --engine {engine_name} --parser {r['parser']} --output raw.txt", "```", "",
          "Generated by [toolcall-check](https://pypi.org/project/toolcall-check/). Wrong or missing diagnosis? "
          "Open an issue there with this report attached."]
    return "\n".join(L)
