"""Drive SGLang's real function-call parsers exactly as its OpenAI server does (serving_chat.py).

Non-streaming: `_process_tool_calls`: has_tool_call(text) then parse_non_stream(text).
Streaming: `_process_tool_call_stream`: parse_stream_chunk(delta) per delta, parse_stream_end() on the
last one, then `_check_for_unstreamed_tool_args` sends any argument tail the parser held back.
SGLang decodes with skip_special_tokens=False when a tool parser is set and streams text, not ids.
"""
from __future__ import annotations

import json

from sglang.srt.entrypoints.openai.protocol import Function, Tool
from sglang.srt.function_call.function_call_parser import FunctionCallParser

from .faketok import MarkerTokenizer

# Per-run request context, as in vllm_driver: reasoning parser, whether the template put <think> in the
# prompt (SGLang's template_manager.force_reasoning), and chat_template_kwargs.
OPTS = {"reasoning_parser": None, "prompt_think": False, "prompt_closed": False, "chat_template_kwargs": None}
REASONING_NAMES = {"qwen3": "qwen3", "glm45": "glm45", "glm47": "glm45", "deepseek_v3": "deepseek-v3"}


def set_request_options(**kw):
    OPTS.update(kw)


def supports_reasoning():
    return True


def _reasoner(markers, stream):
    """serving_chat: ReasoningParser(model_type, stream_reasoning, force_reasoning, request, tokenizer, ...)."""
    if not OPTS["reasoning_parser"]:
        return None
    from sglang.srt.entrypoints.openai.protocol import ChatCompletionRequest
    from sglang.srt.parser.reasoning_parser import ReasoningParser
    req = ChatCompletionRequest(model="m", messages=[{"role": "user", "content": "hi"}],
                                chat_template_kwargs=OPTS["chat_template_kwargs"], stream=stream)
    import inspect
    kw = dict(model_type=REASONING_NAMES.get(OPTS["reasoning_parser"], OPTS["reasoning_parser"]),
              stream_reasoning=stream, force_reasoning=OPTS["prompt_think"], request=req,
              tokenizer=MarkerTokenizer(markers), tool_call_parser_active=True)
    accepted = inspect.signature(ReasoningParser.__init__).parameters  # older versions take fewer arguments
    return ReasoningParser(**{k: v for k, v in kw.items() if k in accepted})
from .util import time_limit

# toolcall-check format -> SGLang --tool-call-parser name
NAMES = {
    "hermes": "hermes", "qwen3_coder": "qwen3_coder", "mistral": "mistral", "mistral_pre_v11": "mistral",
    "llama3_json": "llama3", "pythonic": "pythonic", "deepseek_v3": "deepseekv3", "deepseek_v31": "deepseekv31",
    "kimi_k2": "kimi_k2", "glm45": "glm45", "deepseek_v32": "deepseekv32", "deepseek_v4": "deepseekv4",
    "qwen25": "qwen25", "internlm": "interns1", "glm47": "glm47", "minimax_m2": "minimax-m2", "gemma4": "gemma4",
}


def supports(fmt_name):
    return NAMES.get(fmt_name) in FunctionCallParser.ToolCallParserEnum


def parser_name(fmt_name):
    return NAMES[fmt_name]


def version():
    import importlib.util, os, re
    base = os.path.dirname(importlib.util.find_spec("sglang").origin)
    pinned = os.path.join(base, "TOOLCHECK_VERSION")  # written when sources are unpacked from a wheel
    if os.path.exists(pinned):
        return open(pinned).read().strip()
    try:
        from importlib.metadata import version as v
        return v("sglang")
    except Exception:
        pass
    try:
        src = open(os.path.join(base, "version.py")).read()
        return re.search(r"__version__\s*=\s*['\"]([^'\"]+)", src).group(1)
    except Exception:
        return "unknown"


def _tools(tools):
    return [Tool(type="function", function=Function(name=t["function"]["name"],
                                                    parameters=t["function"].get("parameters")))
            for t in tools or []]


def _parser(name, markers, tools):
    try:
        return FunctionCallParser(tools=_tools(tools), tool_call_parser=name, tokenizer=MarkerTokenizer(markers))
    except TypeError:  # older releases take no tokenizer
        return FunctionCallParser(tools=_tools(tools), tool_call_parser=name)


def pieces(markers, text):
    return MarkerTokenizer(markers).tokenize_pieces(text)


def run_nonstream(name, markers, text, tools, reasoning_parser=None):
    p = _parser(name, markers, tools)
    reasoning = ""
    with time_limit(10):
        rp = _reasoner(markers, stream=False)
        if rp is not None:
            reasoning, text = rp.parse_non_stream(text)
            reasoning, text = reasoning or "", text or ""
        if p.has_tool_call(text):
            normal, items = p.parse_non_stream(text)
        else:
            normal, items = text, []
    return {"reasoning": reasoning, "content": normal or "",
            "calls": [{"name": c.name, "arguments": c.parameters} for c in items], "problems": []}


def run_stream(name, markers, text, tools, split, reasoning_parser=None, texts=None):  # texts: vLLM only
    p = _parser(name, markers, tools)
    groups = split(pieces(markers, text), set(markers))
    content, calls, problems, reasoning = "", {}, [], ""
    rp = _reasoner(markers, stream=True)
    with time_limit(20):
        for gi, g in enumerate(groups):
            delta = "".join(g)
            if rp is not None:  # _process_reasoning_stream, then tool parsing on what is left
                rtext, delta = rp.parse_stream_chunk(delta)
                if gi == len(groups) - 1 and hasattr(rp, "parse_stream_end"):  # older servers have no end flush
                    er, en = rp.parse_stream_end()
                    rtext, delta = (rtext or "") + (er or ""), (delta or "") + (en or "")
                reasoning += rtext or ""
                delta = delta or ""
            normal, items = p.parse_stream_chunk(delta)
            if gi == len(groups) - 1 and hasattr(p, "parse_stream_end"):  # newer servers flush at the end
                end_text, end_items = p.parse_stream_end()
                normal = (normal or "") + end_text
                items = list(items) + list(end_items)
            content += normal or ""
            for it in items:
                c = calls.setdefault(it.tool_index, {"name": None, "arguments": "", "names": 0})
                if it.name:
                    c["names"] += 1
                    c["name"] = it.name
                c["arguments"] += it.parameters or ""
        # _check_for_unstreamed_tool_args
        d = p.detector
        prev, streamed = getattr(d, "prev_tool_call_arr", None), getattr(d, "streamed_args_for_tool", None)
        if prev and streamed and 0 <= len(prev) - 1 < len(streamed):
            i = len(prev) - 1
            exp = prev[i].get("arguments", {})
            exp = exp if isinstance(exp, str) else json.dumps(exp, ensure_ascii=False)
            act = streamed[i]
            rest = exp[len(act):] if exp.startswith(act) else ""
            if rest:
                calls.setdefault(i, {"name": None, "arguments": "", "names": 0})["arguments"] += rest
    out = []
    for i in sorted(calls):
        c = calls[i]
        if c["names"] > 1:
            problems.append(f"call {i}: name sent {c['names']} times")
        if c["name"] is None:
            problems.append(f"call {i}: no name")
        out.append({"name": c["name"], "arguments": c["arguments"]})
    if out and sorted(calls) != list(range(len(calls))):
        problems.append(f"tool call indexes {sorted(calls)} are not 0..{len(calls) - 1}")
    return {"reasoning": reasoning, "content": content, "calls": out, "problems": problems, "deltas": len(groups)}
