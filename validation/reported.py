"""Replay the exact model outputs and stream deltas from users' bug reports against a vLLM version.

    PYTHONPATH=<vllm sources>:. python validation/reported.py

Each entry is copied from the issue's own reproduction. A bug "reproduces" when the client-visible
result differs from what the model wrote; "fixed" when it matches. Run it on several versions to
see when each bug appeared and when it was fixed.
"""
from __future__ import annotations

import json
import logging
import sys

from vllm_sglang_tool_call_parser_debugger import faketok, realtok
import os
if os.environ.get("TOOLCHECK_ENGINE") == "sglang":
    from vllm_sglang_tool_call_parser_debugger import sglang_driver as E
else:
    from vllm_sglang_tool_call_parser_debugger import vllm_driver as E
from vllm_sglang_tool_call_parser_debugger.cases import Call, Case
from vllm_sglang_tool_call_parser_debugger.runner import compare

logging.disable(logging.CRITICAL)


def T(name, props=None):
    return {"type": "function", "function": {"name": name, "parameters": {"type": "object", "properties": props or {}}}}


TOOLS = [T("read_pdf", {"page": {"type": "integer"}}), T("get_current_weather", {"city": {"type": "string"}}),
         T("get_weather", {"city": {"type": "string"}}), T("get_code", {"code": {"type": "integer"}}),
         T("add", {"a": {"type": "number"}, "b": {"type": "number"}}),
         T("multiply", {"a": {"type": "number"}, "b": {"type": "number"}}), T("f")]

DS = ["<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>", "<｜tool▁call▁end｜>", "<｜tool▁sep｜>"]
B, E_, CB, CE, SEP = "<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>", "<｜tool▁call▁end｜>", "<｜tool▁sep｜>"

# issue, parser, markers, skipped-on-decode markers, mode, deltas (streaming) or [text], expected calls, expected content
REPORTED = [
    ("vllm#45439", "qwen3_coder", ["<tool_call>", "</tool_call>"], [], "stream",
     ["<tool_call>\n<function=read_pdf>\n<parameter=page>\n1\n</parameter>\n</function>\n</tool_call>"],
     [Call("read_pdf", {"page": 1})], "", "whole call in one delta: no tool call"),
    ("vllm#45440", "qwen3_coder", ["<tool_call>", "</tool_call>"], [], "stream",
     ["<tool_call>", "\n<function=get_current_weather>\n<parameter=city>\nReno\n</parameter>\n</function>\n</tool_call>"
                     "\n<tool_call>\n<function=read_pdf>\n<parameter=page>\n2\n</parameter>\n</function>\n</tool_call>"],
     [Call("get_current_weather", {"city": "Reno"}), Call("read_pdf", {"page": 2})], "",
     "second call shares a delta with the first call's closing tag: second call dropped"),
    ("vllm#45256", "qwen3_coder", ["<tool_call>", "</tool_call>"], [], "stream",
     ["<tool_call>\n<function=read_pdf>\n<parameter=page>\n1\n</", "parameter>\n</function>\n</tool_call>"],
     [Call("read_pdf", {"page": 1})], "", "closing tags in one delta (stream_interval 8): arguments miss '}'"),
    ("vllm#48294", "llama3_json", ["<|python_tag|>"], ["<|python_tag|>"], "stream",
     ['{"name": "get_weather", "arguments": {"city": "Tokyo"}}'],
     [Call("get_weather", {"city": "Tokyo"})], "", "whole message in one delta: no tool call"),
    ("vllm#48020", "deepseek_v31", DS, [], "stream",
     [B, CB + "get_weather" + SEP + '{"city": "Tokyo"}' + CE, E_],
     [Call("get_weather", {"city": "Tokyo"})], "", "call start and end tokens in one delta: call dropped"),
    ("vllm#48342", "deepseek_v3", DS, [], "stream",
     [B + CB + "function" + SEP + "get_code\n```json\n", '{"code": 1', "23}\n```" + CE, E_],
     [Call("get_code", {"code": 123})], "", "argument tail shares the end token's delta: invalid JSON"),
    ("vllm#48975", "mistral", ["[TOOL_CALLS]", "[ARGS]"], ["[TOOL_CALLS]", "[ARGS]"], "nonstream",
     ['[TOOL_CALLS]get_weather{"city":"San Francisco"}Estimating the weather...'],
     [Call("get_weather", {"city": "San Francisco"})], None, "text after the call ends up inside the arguments"),
    ("vllm#48318", "mistral", ["[TOOL_CALLS]", "[ARGS]"], ["[TOOL_CALLS]", "[ARGS]"], "stream",
     ['I will help.[TOOL_CALLS]add{"a": 3.5, "b": 4}[TOOL_CALLS]multiply{"a": 3, "b": 6}'],
     [Call("add", {"a": 3.5, "b": 4}), Call("multiply", {"a": 3, "b": 6})], "I will help.",
     "content then two calls in one delta: calls merged"),
    ("vllm#47906", "gemma4", ["<|tool_call>", "<tool_call|>", '<|"|>'], None, "nonstream",
     ["<|tool_call>call:f{n:5,x:22.8,b:true,arr:[1,2.5]}<tool_call|>"],
     [Call("f", {"n": 5, "x": 22.8, "b": True, "arr": [1, 2.5]})], "", "bare numbers and booleans returned as strings"),
]


GLM = ["<tool_call>", "</tool_call>", "<arg_key>", "</arg_key>", "<arg_value>", "</arg_value>"]
TOOLS += [T("calculate", {"x": {"type": "integer"}, "y": {"type": "number"}, "tolerance": {"type": "number"},
                          "exact": {"type": "boolean"}, "limit": {"type": ["integer", "null"]},
                          "values": {"type": "array", "items": {"type": "number"}}}),
          T("set_temperature", {"value": {"type": "number"}}), T("first"), T("second")]

REPORTED_SGLANG = [
    ("sglang#27910", "pythonic", [], [], "nonstream", ["[set_temperature(value=-5)]"],
     [Call("set_temperature", {"value": -5})], "", "a negative number drops every call"),
    ("sglang#41316", "gemma4", ["<|tool_call>", "<tool_call|>", '<|"|>'], None, "nonstream",
     ["<|tool_call>call:calculate{exact:true,limit:null,tolerance:1e-05,values:[0,-0.5,1e+21],x:-3,y:2.5}<tool_call|>"],
     [Call("calculate", {"exact": True, "limit": None, "tolerance": 1e-05, "values": [0, -0.5, 1e+21], "x": -3, "y": 2.5})],
     "", "null and exponent numbers returned as strings"),
    ("sglang#33901", "glm47", GLM, [], "stream", ["<tool_call>first</tool_call><tool_call>second</tool_call>"],
     [Call("first", {}), Call("second", {})], "", "two complete calls in the final increment: second lost"),
    ("sglang#42136", "deepseekv31", DS, [], "stream",
     ["Let me check the weather.\n" + B + CB + "get_weather" + SEP + '{"city": "Tokyo"}' + CE + E_],
     [Call("get_weather", {"city": "Tokyo"})], "Let me check the weather.", "text sharing a delta with the call start is dropped"),
    ("sglang#42373", "deepseekv31", DS, [], "stream",
     [B + CB + "get_weather" + SEP + '{"city": "Tokyo"}' + CE + E_],
     [Call("get_weather", {"city": "Tokyo"})], "", "whole call in one delta: arguments lost"),
    ("sglang#42327", "deepseekv3", DS, [], "stream",
     [B + CB + "function" + SEP + "get_weather\n", '```json\n{"city": "Tokyo"}', "\n```" + CE + E_],
     [Call("get_weather", {"city": "Tokyo"})], "", "closing fence and end tokens in one delta: arguments '{}'"),
]


def replay(entry):
    issue, parser, markers, skipped, mode, deltas, calls, content, what = entry
    faketok.set_text_splitter(None)
    faketok.set_skipped(skipped)
    text = "".join(deltas)
    case = Case(issue, calls, before=content or "")
    try:
        if mode == "nonstream":
            got = E.run_nonstream(parser, markers, text, TOOLS)
        else:
            tok = faketok.MarkerTokenizer(markers)
            groups = [tok.tokenize_pieces(d) for d in deltas]
            got = E.run_stream(parser, markers, text, TOOLS, lambda p, m: groups)
    except Exception as e:
        return issue, what, [f"crash: {type(e).__name__}: {e}"]
    if content is None:  # the issue is about arguments only
        got = dict(got, content="")
    return issue, what, compare(case, got)


if __name__ == "__main__":
    v = E.version()
    rows = []
    for entry in (REPORTED_SGLANG if os.environ.get("TOOLCHECK_ENGINE") == "sglang" else REPORTED):
        if not (entry[1] in getattr(E, "NAMES", {}).values() or E.supports(entry[1])):
            rows.append((entry[0], entry[8], "parser not in this version"))
            continue
        issue, what, errs = replay(entry)
        rows.append((issue, what, "REPRODUCES: " + errs[0] if errs else "fixed (matches the model output)"))
    print(f"{'SGLang' if os.environ.get('TOOLCHECK_ENGINE') == 'sglang' else 'vLLM'} {v}")
    for r in rows:
        print(f"  {r[0]:11s} {r[2][:110]}")
    if "--json" in sys.argv:
        print(json.dumps({"version": v, "results": rows}))
