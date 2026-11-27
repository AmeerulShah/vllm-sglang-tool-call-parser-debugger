"""A lenient, independent reading of what the model meant: the tool calls it wrote and its text.

The engine's parser is what we are checking, so the expected answer must come from somewhere else. This
reader is deliberately forgiving (a missing closing tag, pretty-printed JSON, a stray special token, a
missing start marker) and conservative about prose: markup inside a code fence or inline backticks is
quoted text, not a call. It returns None when it can't tell; then no expectation is claimed.
"""
from __future__ import annotations

import ast
import json
import re

_DEC = json.JSONDecoder()
_NAME = r"[A-Za-z_][\w.\-]*"


def _json_at(s, i=0):
    """Parse one JSON value starting at s[i:] (after whitespace); return (value, end) or (None, i)."""
    m = re.compile(r"\s*").match(s, i)
    try:
        return _DEC.raw_decode(s, m.end())
    except (json.JSONDecodeError, ValueError):
        return None, i


def _value(raw, prop_type=None):
    """A parameter written as text: JSON if it parses (and the schema doesn't say string), else the string."""
    raw = raw.strip("\n")
    if prop_type == "string":
        return raw
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, ValueError):
        return raw


def _quoted_spans(text):
    """Character ranges inside ``` fences or `inline code`: markup there is quoted, not a call."""
    spans = [(m.start(), m.end()) for m in re.finditer(r"```.*?(?:```|$)", text, re.S)]
    for m in re.finditer(r"`[^`\n]+`", text):
        if not any(a <= m.start() < b for a, b in spans):
            spans.append((m.start(), m.end()))
    return spans


def _inside(pos, spans):
    return any(a <= pos < b for a, b in spans)


def _types(tools, name):
    for t in tools or []:
        f = t.get("function", t)
        if f.get("name") == name:
            return {k: (v or {}).get("type") for k, v in ((f.get("parameters") or {}).get("properties") or {}).items()}
    return {}


def read(fmt, text, tools=None):
    """Returns {"calls": [{"name", "args"}], "quoted": n_quoted_blocks, "content": text outside calls} or None."""
    spans = _quoted_spans(text)
    calls, outside, quoted, last = [], [], 0, 0

    def add(start, end, name, args):
        nonlocal last, quoted
        if _inside(start, spans):
            quoted += 1
            return
        outside.append(text[last:start])
        calls.append({"name": name, "args": args})
        last = end

    if fmt in ("hermes", "qwen25"):
        for m in re.finditer(r"<tool_call>", text):
            obj, end = _json_at(text, m.end())
            if isinstance(obj, dict) and "name" in obj:
                close = re.compile(r"\s*</tool_call>").match(text, end)
                add(m.start(), close.end() if close else end, obj["name"], obj.get("arguments", obj.get("parameters", {})))
    elif fmt in ("qwen3_coder", "qwen3_xml"):
        for m in re.finditer(r"<tool_call>(.*?)(?:</tool_call>|$)", text, re.S):
            body = m.group(1)
            for f in re.finditer(r"(?:<|<\|im_start\|>)function=(" + _NAME + r")>(.*?)(?:</function>|(?=<function=)|$)", body, re.S):
                types = _types(tools, f.group(1))
                args = {}
                for p in re.finditer(r"<parameter=(" + _NAME + r")>(.*?)(?=</parameter>|<parameter=|</function>|$)", f.group(2), re.S):
                    args[p.group(1)] = _value(p.group(2), types.get(p.group(1)))
                add(m.start() if not calls or True else m.start(), m.end(), f.group(1), args)
    elif fmt in ("glm45", "glm47"):
        for m in re.finditer(r"<tool_call>\s*(" + _NAME + r")\s*(.*?)</tool_call>", text, re.S):
            types = _types(tools, m.group(1))
            args = {}
            for p in re.finditer(r"<arg_key>(.*?)</arg_key>\s*(?:<arg_value>)?(.*?)</arg_value>", m.group(2), re.S):
                args[p.group(1).strip()] = _value(p.group(2), types.get(p.group(1).strip()))
            add(m.start(), m.end(), m.group(1), args)
    elif fmt == "deepseek_v3":
        for m in re.finditer(r"<｜tool▁call▁begin｜>\s*function\s*<｜tool▁sep｜>\s*(" + _NAME + r")\s*```(?:json)?\s*(.*?)\s*```\s*<｜tool▁call▁end｜>", text, re.S):
            obj, _ = _json_at(m.group(2))
            add(m.start(), m.end(), m.group(1), obj if isinstance(obj, dict) else {})
    elif fmt == "deepseek_v31":
        for m in re.finditer(r"<｜tool▁call▁begin｜>\s*(" + _NAME + r")\s*<｜tool▁sep｜>", text):
            obj, end = _json_at(text, m.end())
            close = re.compile(r"\s*<｜tool▁call▁end｜>").match(text, end)
            add(m.start(), close.end() if close else end, m.group(1), obj if isinstance(obj, dict) else {})
    elif fmt in ("deepseek_v32", "deepseek_v4"):
        for m in re.finditer(r'<｜DSML｜invoke name="(' + _NAME + r')">(.*?)</｜DSML｜invoke>', text, re.S):
            args = {}
            for p in re.finditer(r'<｜DSML｜parameter name="([^"]+)" string="(true|false)">(.*?)</｜DSML｜parameter>', m.group(2), re.S):
                args[p.group(1)] = p.group(3) if p.group(2) == "true" else _value(p.group(3))
            add(m.start(), m.end(), m.group(1), args)
    elif fmt == "minimax_m2":
        for m in re.finditer(r'<invoke name="(' + _NAME + r')">(.*?)</invoke>', text, re.S):
            types = _types(tools, m.group(1))
            args = {p.group(1): _value(p.group(2), types.get(p.group(1)))
                    for p in re.finditer(r'<parameter name="([^"]+)">(.*?)</parameter>', m.group(2), re.S)}
            add(m.start(), m.end(), m.group(1), args)
    elif fmt == "kimi_k2":
        for m in re.finditer(r"<\|tool_call_begin\|>\s*(?:functions\.)?(" + _NAME + r")(?::\d+)?\s*<\|tool_call_argument_begin\|>", text):
            obj, end = _json_at(text, m.end())
            close = re.compile(r"\s*<\|tool_call_end\|>").match(text, end)
            add(m.start(), close.end() if close else end, m.group(1), obj if isinstance(obj, dict) else {})
    elif fmt == "gemma4":
        return None  # its custom value syntax is the parser's job; no independent expectation
    elif fmt == "llama3_json":
        start = text.find("<|python_tag|>")
        i = start + len("<|python_tag|>") if start >= 0 else 0
        obj, end = _json_at(text, i)
        if isinstance(obj, dict) and "name" in obj and isinstance(obj.get("parameters", obj.get("arguments")), dict):
            add(start if start >= 0 else 0, end, obj["name"], obj.get("parameters", obj.get("arguments")))
    elif fmt == "pythonic":
        try:
            node = ast.parse(text.strip(), mode="eval").body
            if isinstance(node, ast.List) and all(isinstance(c, ast.Call) for c in node.elts):
                for c in node.elts:
                    add(0, len(text), ast.unparse(c.func), {k.arg: ast.literal_eval(k.value) for k in c.keywords})
        except Exception:
            pass
    elif fmt == "olmo3":
        m = re.search(r"<function_calls>(.*?)(?:</function_calls>|$)", text, re.S)
        body = m.group(1) if m else text
        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        parsed = []
        for ln in lines:
            try:
                node = ast.parse(re.sub(r"\b(null|true|false)\b", lambda x: {"null": "None", "true": "True",
                                                                          "false": "False"}[x.group(1)], ln),
                                 mode="eval").body
                if not isinstance(node, ast.Call):
                    raise ValueError
                parsed.append((ast.unparse(node.func), {k.arg: ast.literal_eval(k.value) for k in node.keywords}))
            except Exception:
                parsed = None
                break
        if parsed and (m or lines):
            start = m.start() if m else 0
            end = m.end() if m else len(text)
            for i, (n, a) in enumerate(parsed):
                if i == 0:
                    add(start, end, n, a)
                else:
                    calls.append({"name": n, "args": a})
    elif fmt == "mistral":
        for m in re.finditer(r"\[TOOL_CALLS\]\s*(" + _NAME + r")\s*(?:\[ARGS\])?", text):
            obj, end = _json_at(text, m.end())
            if isinstance(obj, dict):
                add(m.start(), end, m.group(1), obj)
    elif fmt == "mistral_pre_v11":
        m = re.search(r"\[TOOL_CALLS\]", text)
        if m:
            obj, end = _json_at(text, m.end())
            for o in obj if isinstance(obj, list) else []:
                if isinstance(o, dict) and "name" in o:
                    calls.append({"name": o["name"], "args": o.get("arguments", {})})
            outside.append(text[:m.start()])
            last = end
    elif fmt == "jamba":
        m = re.search(r"<tool_calls>", text)
        if m:
            obj, end = _json_at(text, m.end())
            for o in obj if isinstance(obj, list) else []:
                if isinstance(o, dict) and "name" in o:
                    calls.append({"name": o["name"], "args": o.get("arguments", {})})
            outside.append(text[:m.start()])
            close = re.compile(r"\s*</tool_calls>").match(text, end)
            last = close.end() if close else end
    elif fmt == "internlm":
        for m in re.finditer(r"<\|action_start\|>\s*<\|plugin\|>", text):
            obj, end = _json_at(text, m.end())
            if isinstance(obj, dict) and "name" in obj:
                close = re.compile(r"\s*<\|action_end\|>").match(text, end)
                add(m.start(), close.end() if close else end, obj["name"], obj.get("parameters", obj.get("arguments", {})))
    else:
        return None
    outside.append(text[last:])
    content = "".join(outside)
    if calls:  # wrapper tokens around the calls are markup, not text
        content = re.sub(_WRAPPERS, "", content)
    return {"calls": calls, "quoted": quoted, "content": content}


_WRAPPERS = ("|".join(re.escape(w) for w in [
    "<minimax:tool_call>", "</minimax:tool_call>", "<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>",
    "<|tool_calls_section_begin|>", "<|tool_calls_section_end|>", "<｜DSML｜function_calls>", "</｜DSML｜function_calls>",
    "<｜DSML｜tool_calls>", "</｜DSML｜tool_calls>", "<|python_tag|>", "<|eom_id|>", "<|eot_id|>", "<|action_end|>"]))
