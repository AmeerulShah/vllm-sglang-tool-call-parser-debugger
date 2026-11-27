"""Check one real model output: is the parser at fault, is the output malformed, or does another parser fit?

    toolcall-check --engine vllm --parser hermes --output raw.txt [--tools tools.json]

The raw output must keep special tokens (e.g. from the server log, or a non-streaming request with
"skip_special_tokens": false). Without --tools, tools are inferred from the call names found.
"""
from __future__ import annotations

import json

from .chunking import STRATEGIES
from .formats import FORMATS
from .minimize import describe, minimize
from .runner import _safe, configure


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
        for fmt, (_, markers) in FORMATS.items():
            if engine.supports(fmt):
                configure(fmt)
                out[fmt] = _safe(engine.run_nonstream, engine.parser_name(fmt), markers, text, t)
        return out
    if tools:
        return one_pass(tools), tools
    # Servers only parse calls when the request declares tools, so declare every name that could be one.
    t = _tools_for(candidate_names(text))
    return one_pass(t), t


def _missing_marker(engine, text, tools, only=None):
    """Does putting a format's start marker in front make some parser read a call?"""
    starts = {"mistral_pre_v11": "[TOOL_CALLS] ", "llama3_json": "<|python_tag|>"}
    for fmt, (_, markers) in FORMATS.items():
        if (only and fmt != only) or not engine.supports(fmt) or not markers:
            continue
        m = starts.get(fmt, markers[0])
        if text.lstrip().startswith(m.strip()):
            continue
        configure(fmt)
        got, _ = _safe(engine.run_nonstream, engine.parser_name(fmt), markers, m + text, tools)
        if _plausible(got):
            return fmt, m.strip()
    return None


def diagnose(engine, fmt, text, tools=None):
    """Returns a dict with a verdict and the evidence behind it."""
    markers = FORMATS[fmt][1]
    name = engine.parser_name(fmt)
    found, tools = recognize(engine, text, tools)
    configure(fmt)
    ns, crash = found.get(fmt, (None, "parser not supported by this engine"))
    # other parsers that read real calls here, most specific first (more of their markers in the text)
    alt = sorted((f for f, (g, c) in found.items() if f != fmt and _plausible(g)),
                 key=lambda f: -sum(text.count(m) for m in FORMATS[f][1]))
    r = {"parser": name, "format": fmt, "non_streaming": ns, "crash": crash, "streaming": [], "verdict": "",
         "advice": [], "other_parsers_that_find_calls": alt}

    if crash:
        r["verdict"] = f"The {name} parser crashes on this output without streaming: {crash}"
        r["advice"].append("Report it upstream with this output attached (`toolcall-check` wrote it to the report).")
        return r
    leaked = _leaks(markers, ns)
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
    "hermes": r"<tool_call>.*?</tool_call>", "qwen3_coder": r"<tool_call>.*?</tool_call>",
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
        if fmt in ("hermes", "qwen3_coder", "glm45", "glm47") and len(result.get("calls", [])) < n_blocks:
            out.append(f"{n_blocks} tool-call block(s) in your output, {len(result.get('calls', []))} call(s) returned")
    return out


def to_markdown(engine_name, version, r, text):
    ns = r["non_streaming"] or {}
    L = [f"# toolcall-check: your output on {engine_name} {version}, `--tool-call-parser {r['parser']}`", "",
         f"**{r['verdict']}**", ""]
    if r["advice"]:
        L += ["What to do:", ""] + [f"- {a}" for a in r["advice"]] + [""]
    L += ["Without streaming the parser returns:", "```json",
          json.dumps({"content": ns.get("content"), "tool_calls": ns.get("calls")}, ensure_ascii=False, indent=1),
          "```", ""]
    for i, s in enumerate(r["streaming"], 1):
        L += [f"## Streaming difference {i}", "",
              f"Fails in {len(s['splits_failed'])} of {s['splits_total']} delta splits"
              + ("" if s["one_token_ok"] else ", including one token per delta") + ".", ""]
        if s["shared"]:
            L += ["Triggered when these arrive in one delta: " + ", ".join(f"`{x}`" for x in s["shared"]), ""]
        L += ["Minimal deltas:", "```json", json.dumps(s["deltas"], ensure_ascii=False, indent=1), "```", ""]
        L += [f"- {e}" for e in s["errors"]]
        L += [("- Streaming matches your output here." if s["matches_output"] else
               "- Compared with your output: " + "; ".join(s["vs_output"]) + ".")] + [""]
    if r["other_parsers_that_find_calls"]:
        L += ["Other parsers that find tool calls in this output: "
              + ", ".join(f"`{p}`" for p in r["other_parsers_that_find_calls"]), ""]
    L += ["Your output:", "```text", text, "```", "",
          "Wrong or missing diagnosis? Open an issue with this report attached: "
          "https://github.com/<owner>/toolcall-check/issues/new?template=wrong-diagnosis.md"]
    return "\n".join(L)
