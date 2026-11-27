"""Drive vLLM's real parser code exactly as its OpenAI server does, in the version installed.

Non-streaming: `parser.parse(text, request, ...)` (serving.py), or the tool parser's
`extract_tool_calls` in versions before `parse()`.
Streaming: one `ChatStreamProcessor` per request, `step()` per delta (0.31+); `parse_delta(...,
finished=)` before that; and in earlier versions `parse_delta` plus the server's own end-of-stream
argument flush.
"""
from __future__ import annotations

import json
import signal
import traceback
from contextlib import contextmanager

import inspect
import json as _json

from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
from vllm.parser.parser_manager import ParserManager

try:  # 0.31+: the server wraps each choice in a ChatStreamProcessor
    from vllm.entrypoints.openai.chat_completion.stream_processor import ChatStreamProcessor
except ImportError:
    ChatStreamProcessor = None

from .faketok import MarkerTokenizer
from .util import Timeout, time_limit  # noqa: F401

PROMPT_IDS = [0]  # the server passes the rendered prompt ids; parsers read them for reasoning state

# Per-run request context, set by the runner: which reasoning parser, whether the chat template put the
# think-start token in the prompt, and chat_template_kwargs (e.g. enable_thinking).
OPTS = {"reasoning_parser": None, "prompt_think": False, "chat_template_kwargs": None}


def set_request_options(**kw):
    OPTS.update(kw)


def _prompt_ids(tok):
    return PROMPT_IDS + ([tok.convert_tokens_to_ids("<think>")] if OPTS["prompt_think"] else [])




def make_request(tools, stream):
    kw = {"chat_template_kwargs": OPTS["chat_template_kwargs"]} if OPTS["chat_template_kwargs"] else {}
    if tools:  # servers reject tool_choice without tools
        kw.update(tools=tools, tool_choice="auto")
    return ChatCompletionRequest(model="m", messages=[{"role": "user", "content": "hi"}], stream=stream, **kw)


def build(parser_name, markers, reasoning_parser=None):
    tok = MarkerTokenizer(markers)
    kw = dict(tool_parser_name=parser_name, reasoning_parser_name=reasoning_parser, enable_auto_tools=True,
              tokenizer=tok)
    accepted = inspect.signature(ParserManager.get_parser).parameters
    cls = ParserManager.get_parser(**{k: v for k, v in kw.items() if k in accepted})
    return tok, cls


def _server_source():
    # Read, don't import: the server module pulls in the whole engine.
    import importlib.util
    import os
    base = os.path.dirname(importlib.util.find_spec("vllm").origin)
    with open(os.path.join(base, "entrypoints", "openai", "chat_completion", "serving.py")) as fh:
        return fh.read()


_SRC = _server_source()
_SERVER_USES_PARSE = "parser.parse(" in _SRC
_PARSE_DELTA_HAS_FINISHED = "finished=output.finish_reason" in _SRC or ChatStreamProcessor is not None


def _legacy_flush(p, d):
    """Replicates `_should_check_for_unstreamed_tool_arg_tokens` + `_create_remaining_args_delta`
    from serving.py of versions without `finished=`: on the last chunk the server sends whatever
    part of the arguments the parser has not streamed, replacing that chunk's delta."""
    from vllm.entrypoints.openai.engine.protocol import DeltaFunctionCall, DeltaMessage, DeltaToolCall
    tp = getattr(p, "tool_parser", None)
    if not (tp and d and d.tool_calls and d.tool_calls[0] and d.tool_calls[0].function
            and d.tool_calls[0].function.arguments is not None and len(tp.prev_tool_call_arr) > 0):
        return d
    index = len(tp.prev_tool_call_arr) - 1
    latest = len(d.tool_calls[0].function.arguments) if isinstance(d.tool_calls[0].function.arguments, str) else 0
    args = tp.prev_tool_call_arr[index].get("arguments", {})
    expected = args if isinstance(args, str) else _json.dumps(args, ensure_ascii=False)
    actual = tp.streamed_args_for_tool[index]
    if latest > 0:
        actual = actual[:-latest]
    orig = next((tc for tc in d.tool_calls if tc.index == index), None)
    fn = orig.function if orig else None
    return DeltaMessage(tool_calls=[DeltaToolCall(index=index, id=orig.id if orig else None,
                                                  type=orig.type if orig else None,
                                                  function=DeltaFunctionCall(name=fn.name if fn else None,
                                                                             arguments=expected.replace(actual, "", 1)))])


def pieces(markers, text):
    return MarkerTokenizer(markers).tokenize_pieces(text)


def parser_name(fmt_name):
    from .formats import PARSER_NAME
    return PARSER_NAME.get(fmt_name, fmt_name)


def supports(fmt_name):
    from vllm.tool_parsers import ToolParserManager
    from .formats import PARSER_NAME
    name = PARSER_NAME.get(fmt_name, fmt_name)
    reg = set(getattr(ToolParserManager, "tool_parsers", {})) | set(getattr(ToolParserManager, "lazy_parsers", {}))
    return name in reg


def parser_used(fmt_name, tool_choice):
    """Does the server run the tool-call parser for this tool_choice? With "required" or a named tool,
    vLLM decodes with structured output and parses JSON itself, unless the parser opts out."""
    if tool_choice in (None, "auto"):
        return True
    if tool_choice == "none":
        return False
    from vllm.tool_parsers import ToolParserManager
    try:
        cls = ToolParserManager.get_tool_parser(parser_name(fmt_name))
    except Exception:
        return True
    return getattr(cls, "supports_required_and_named", True) is False


def version():
    import vllm
    return getattr(vllm, "__version__", "unknown")


def _make_parser(cls, tok, req):
    """As serving.py's _make_parser: the parser is built with the request's chat_template_kwargs."""
    kw = {"chat_template_kwargs": OPTS["chat_template_kwargs"] or {}}
    try:
        return cls(tok, req.tools, **kw)
    except TypeError:  # older versions take (tokenizer, tools) only
        return cls(tok, req.tools)


def supports_reasoning():
    return _SERVER_USES_PARSE


def run_nonstream(parser_name, markers, text, tools, reasoning_parser=None):
    reasoning_parser = reasoning_parser or OPTS["reasoning_parser"]
    tok, cls = build(parser_name, markers, reasoning_parser)
    req = make_request(tools, stream=False)
    p = _make_parser(cls, tok, req)
    req = p.adjust_request(req)
    ids = tok.encode(text)
    with time_limit(10):
        if _SERVER_USES_PARSE:
            reasoning, content, calls = p.parse(text, req, enable_auto_tools=True, model_output_token_ids=ids)
        else:  # <= 0.2x full generator: reasoning parser first, then the tool parser on the content only
            reasoning, content = None, text
            if reasoning_parser and getattr(p, "reasoning_parser", None) is not None:
                reasoning, content = p.extract_reasoning(text, req)
            info = p.tool_parser.extract_tool_calls(content if content is not None else "", request=req)
            calls = [tc.function for tc in info.tool_calls or []] if info.tools_called else []
            if info.tools_called:
                content = info.content
    return {"reasoning": reasoning or "", "content": content or "",
            "calls": [{"name": c.name, "arguments": c.arguments} for c in (calls or [])], "problems": []}


def run_stream(parser_name, markers, text, tools, split, reasoning_parser=None):
    """Feed the output in deltas chosen by `split`; rebuild the message a client would see."""
    reasoning_parser = reasoning_parser or OPTS["reasoning_parser"]
    tok, cls = build(parser_name, markers, reasoning_parser)
    req = make_request(tools, stream=True)
    p = _make_parser(cls, tok, req)
    req = p.adjust_request(req)
    proc = ChatStreamProcessor(req, p, enable_auto_tools=True, parser_cls=cls) if ChatStreamProcessor else None
    pieces = tok.tokenize_pieces(text)
    groups = split(pieces, set(markers))
    content, reasoning, calls, problems = "", "", [], []
    skip_special = getattr(req, "skip_special_tokens", True)
    with time_limit(20):
        for gi, g in enumerate(groups):
            ids = [tok.convert_tokens_to_ids(x) for x in g]
            delta_text = tok.decode(ids, skip_special_tokens=skip_special)
            fin = "stop" if gi == len(groups) - 1 else None
            if proc is not None:
                d = proc.step(delta_text, ids, fin, _prompt_ids(tok)).delta
            elif _PARSE_DELTA_HAS_FINISHED:  # 0.2x-0.30: serving.py calls parse_delta(..., finished=)
                d = p.parse_delta(delta_text=delta_text, delta_token_ids=ids, request=req,
                                  prompt_token_ids=_prompt_ids(tok), finished=fin is not None)
            else:  # earlier: parse_delta, then the server's own end-of-stream argument flush
                d = p.parse_delta(delta_text=delta_text, delta_token_ids=ids, request=req, prompt_token_ids=_prompt_ids(tok))
                if fin:
                    d = _legacy_flush(p, d)
            if d is None:
                continue
            content += d.content or ""
            reasoning += d.reasoning or ""
            for tc in d.tool_calls or []:
                while len(calls) <= tc.index:
                    calls.append({"name": None, "arguments": "", "ids": 0, "names": 0, "type": False,
                                  "first": None})
                c = calls[tc.index]
                if c["first"] is None:  # what the client sees in the first delta of this call
                    c["first"] = {"id": bool(tc.id), "type": getattr(tc, "type", None) == "function"}
                if getattr(tc, "type", None) == "function":
                    c["type"] = True
                if tc.id:
                    c["ids"] += 1
                if tc.function and tc.function.name:
                    c["names"] += 1
                    c["name"] = (c["name"] or "") + tc.function.name if c["names"] > 1 else tc.function.name
                if tc.function and tc.function.arguments:
                    c["arguments"] += tc.function.arguments
    for i, c in enumerate(calls):
        if c["names"] > 1:
            problems.append(f"call {i}: name sent {c['names']} times")
        if c["ids"] > 1:
            problems.append(f"call {i}: id sent {c['ids']} times")
        if c["ids"] == 0:
            problems.append(f"call {i}: no id sent")
        elif c["first"] and not c["first"]["id"]:
            problems.append(f"call {i}: id missing from the call's first delta")
        if not c["type"]:
            problems.append(f'call {i}: type "function" never sent')
        if c["name"] is None:
            problems.append(f"call {i}: no name")
    return {"reasoning": reasoning, "content": content,
            "calls": [{"name": c["name"], "arguments": c["arguments"]} for c in calls], "problems": problems,
            "deltas": len(groups)}


def _norm(s):
    return " ".join((s or "").split())


def compare(case, got):
    """What a client would get wrong, in plain words. Empty list = correct."""
    errs = list(got.get("problems", []))
    want = case.calls
    if len(got["calls"]) != len(want):
        errs.append(f"expected {len(want)} tool call(s), got {len(got['calls'])}")
    for i, (w, g) in enumerate(zip(want, got["calls"])):
        if g["name"] != w.name:
            errs.append(f"call {i}: name {g['name']!r}, expected {w.name!r}")
        try:
            a = json.loads(g["arguments"]) if g["arguments"] else {}
            if a != w.args:
                errs.append(f"call {i}: arguments {json.dumps(a, ensure_ascii=False)[:120]} != expected "
                            f"{json.dumps(w.args, ensure_ascii=False)[:120]}")
        except json.JSONDecodeError:
            errs.append(f"call {i}: arguments are not valid JSON: {g['arguments'][:120]!r}")
    if _norm(got["content"]) != _norm(case.before + (" " + case.after if case.after else "")):
        errs.append(f"content {got['content'][:100]!r}, expected {(case.before + case.after)[:100]!r}")
    return errs


def check(parser_name, fmt, markers, case, strategies, tools):
    text = fmt(case) + ("\n" + case.after if case.after else "")
    results = []
    try:
        got = run_nonstream(parser_name, markers, text, tools)
        results.append(("non-streaming", compare(case, got)))
    except Exception as e:
        results.append(("non-streaming", [f"crash: {type(e).__name__}: {str(e)[:160]}"]))
    for s in strategies:
        try:
            got = run_stream(parser_name, markers, text, tools, s)
            results.append((s.__name__, compare(case, got)))
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)[-1]
            results.append((s.__name__, [f"crash: {type(e).__name__}: {str(e)[:120]} at {tb.filename.split('/')[-1]}:{tb.lineno}"]))
    return text, results
