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

try:
    from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
except ImportError:  # before 0.16
    from vllm.entrypoints.openai.protocol import ChatCompletionRequest
try:  # 0.16+
    from vllm.parser.parser_manager import ParserManager
except ImportError:
    ParserManager = None

try:  # 0.31+: the server wraps each choice in a ChatStreamProcessor
    from vllm.entrypoints.openai.chat_completion.stream_processor import ChatStreamProcessor
except ImportError:
    ChatStreamProcessor = None

from .faketok import MarkerTokenizer
from .util import Timeout, time_limit  # noqa: F401

PROMPT_IDS = [0]  # the server passes the rendered prompt ids; parsers read them for reasoning state

# Per-run request context, set by the runner: which reasoning parser, whether the chat template put the
# think-start token in the prompt, and chat_template_kwargs (e.g. enable_thinking).
OPTS = {"reasoning_parser": None, "prompt_think": False, "prompt_closed": False, "chat_template_kwargs": None}


def _delta_types():
    try:  # 0.16+
        from vllm.entrypoints.openai.engine.protocol import DeltaFunctionCall, DeltaMessage, DeltaToolCall
    except ImportError:  # 0.13-0.15
        from vllm.entrypoints.openai.protocol import DeltaFunctionCall, DeltaMessage, DeltaToolCall
    return DeltaFunctionCall, DeltaMessage, DeltaToolCall


def set_request_options(**kw):
    OPTS.update(kw)


def _prompt_ids(tok):
    if OPTS.get("prompt_closed"):  # the template wrote <think></think>: thinking is off
        return PROMPT_IDS + [tok.convert_tokens_to_ids("<think>"), tok.convert_tokens_to_ids("</think>")]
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
    for rel in (("chat_completion", "serving.py"), ("serving_chat.py",)):  # serving_chat.py before 0.16
        path = os.path.join(base, "entrypoints", "openai", *rel)
        if os.path.exists(path):
            with open(path) as fh:
                return fh.read()
    return ""


_SRC = _server_source()
_SERVER_USES_PARSE = "parser.parse(" in _SRC
_PARSE_DELTA_HAS_FINISHED = "finished=output.finish_reason" in _SRC or ChatStreamProcessor is not None
# Before 0.20 the server runs the reasoning parser and the tool parser itself, in serving.py's own loop.
_CLASSIC = ChatStreamProcessor is None and "parse_delta(" not in _SRC and not _SERVER_USES_PARSE
# 0.19 flushes unstreamed arguments only when the tool parser recorded a call; 0.16-0.18 also flush without one.
_FLUSH_NEEDS_CALLS = "and auto_tools_called:" in _SRC
# 0.19 routes everything to content when the prompt already ended the reasoning, in the reasoning-only branch too.
_PROMPT_END_REASONING_ONLY = "if prompt_is_reasoning_end_arr[i]:\n                            delta_message = DeltaMessage(content=delta_text)" in _SRC


def _legacy_flush(p, d):
    """Replicates `_should_check_for_unstreamed_tool_arg_tokens` + `_create_remaining_args_delta`
    from serving.py of versions without `finished=`: on the last chunk the server sends whatever
    part of the arguments the parser has not streamed, replacing that chunk's delta."""
    DeltaFunctionCall, DeltaMessage, DeltaToolCall = _delta_types()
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


def _classic_parsers(parser_name, markers, reasoning_parser, req):
    """0.16-0.19: the server builds the tool parser and the reasoning parser separately (serving.py)."""
    from vllm.tool_parsers import ToolParserManager
    tok = MarkerTokenizer(markers)
    tcls = ToolParserManager.get_tool_parser(parser_name)

    def make():
        try:
            return tcls(tok, req.tools)
        except TypeError:  # 0.16-0.18: (tokenizer) only
            return tcls(tok)
    if req.tools:  # the renderer lets a throwaway parser adjust the request (e.g. keep special tokens)
        req = make().adjust_request(request=req)
    tp = make()
    rp = None
    if reasoning_parser:
        from vllm.reasoning import ReasoningParserManager
        rcls = ReasoningParserManager.get_reasoning_parser(reasoning_parser)
        try:
            rp = rcls(tok, chat_template_kwargs=OPTS["chat_template_kwargs"] or {})
        except TypeError:
            rp = rcls(tok)
    return tok, tp, rp, req


def _classic_nonstream(parser_name, markers, text, tools, reasoning_parser):
    req = make_request(tools, stream=False)
    tok, tp, rp, req = _classic_parsers(parser_name, markers, reasoning_parser, req)
    with time_limit(10):
        reasoning, content = rp.extract_reasoning(text, request=req) if rp else (None, text)
        calls = []
        if tools:
            info = tp.extract_tool_calls(content if content is not None else "", request=req)
            if info is not None and info.tools_called:
                calls = [tc.function for tc in info.tool_calls]
                content = info.content
                if content and content.strip() == "":
                    content = None
    return {"reasoning": reasoning or "", "content": content or "",
            "calls": [{"name": c.name, "arguments": c.arguments} for c in calls], "problems": []}


def _classic_flush(tp, d):
    """serving.py's last-chunk check for argument text the tool parser has not streamed yet."""
    DeltaFunctionCall, DeltaMessage, DeltaToolCall = _delta_types()
    called = len(tp.prev_tool_call_arr) > 0
    if not (d and d.tool_calls and d.tool_calls[0] and d.tool_calls[0].function
            and d.tool_calls[0].function.arguments is not None):
        return d
    if _FLUSH_NEEDS_CALLS and not called:
        return d
    index = len(tp.prev_tool_call_arr) - 1 if called else 0
    latest = len(d.tool_calls[0].function.arguments) if isinstance(d.tool_calls[0].function.arguments, str) else 0
    try:  # an IndexError here is the server's own crash (serving.py does the same lookups)
        args = tp.prev_tool_call_arr[index].get("arguments", {})
        actual = tp.streamed_args_for_tool[index]
    except IndexError as e:
        e._where = "serving.py's end-of-stream argument flush (streamed_args_for_tool[index])"
        raise
    expected = args if isinstance(args, str) else _json.dumps(args, ensure_ascii=False)
    if latest > 0:
        actual = actual[:-latest]
    remaining = expected.replace(actual, "", 1)
    orig = next((tc for tc in d.tool_calls if tc.index == index), None)
    fn = orig.function if orig else None
    return DeltaMessage(tool_calls=[DeltaToolCall(index=index, id=orig.id if orig else None,
                                                  type=orig.type if orig else None,
                                                  function=DeltaFunctionCall(name=fn.name if fn else None,
                                                                             arguments=remaining))])


class _ClassicStream:
    """serving.py's streaming loop of 0.16-0.19 for one choice with tool_choice auto: the reasoning parser
    until the reasoning ends, then the tool parser on the rest, then the end-of-stream argument flush."""

    def __init__(self, tok, tp, rp, req, tools):
        self.tok, self.tp, self.rp, self.req, self.auto = tok, tp, rp, req, bool(tools)
        self.prev_text, self.prev_ids = "", []
        self.reasoning_end, self.added_content = False, False
        self.prompt_end = rp.is_reasoning_end(_prompt_ids(tok)) if rp else None

    def step(self, delta_text, ids, finished):
        DeltaMessage = _delta_types()[1]
        tp, rp, req = self.tp, self.rp, self.req
        previous_text, previous_ids = self.prev_text, self.prev_ids
        current_text = previous_text + delta_text
        current_ids = previous_ids + list(ids) if previous_ids else list(ids)
        d = None
        if self.auto and rp:
            out_ids = list(ids)
            if not self.reasoning_end:
                if self.prompt_end:
                    self.reasoning_end = True
                    current_ids = out_ids
                else:
                    d = rp.extract_reasoning_streaming(previous_text, current_text, delta_text, previous_ids,
                                                       current_ids, out_ids)
                    if rp.is_reasoning_end(out_ids):
                        self.reasoning_end = True
                        current_ids = rp.extract_content_ids(out_ids)
                        if d and d.content:
                            current_text = d.content
                            d.content = None
                        else:
                            current_text = ""
            if self.reasoning_end:
                delta_ids = out_ids
                if not self.added_content:
                    self.added_content = True
                    previous_text, previous_ids = "", []
                    delta_text, delta_ids = current_text, current_ids
                d = tp.extract_tool_calls_streaming(previous_text=previous_text, current_text=current_text,
                                                    delta_text=delta_text, previous_token_ids=previous_ids,
                                                    current_token_ids=current_ids, delta_token_ids=delta_ids,
                                                    request=req)
        elif self.auto:
            d = tp.extract_tool_calls_streaming(previous_text=previous_text, current_text=current_text,
                                                delta_text=delta_text, previous_token_ids=previous_ids,
                                                current_token_ids=current_ids, delta_token_ids=list(ids), request=req)
        elif rp:
            if self.prompt_end and _PROMPT_END_REASONING_ONLY:
                d = DeltaMessage(content=delta_text)
            else:
                d = rp.extract_reasoning_streaming(previous_text, current_text, delta_text, previous_ids,
                                                   current_ids, list(ids))
        else:
            d = DeltaMessage(content=delta_text)
        self.prev_text, self.prev_ids = current_text, current_ids
        if finished:
            if d is None:
                d = DeltaMessage()
            if self.auto:
                d = _classic_flush(tp, d)
        return d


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
    if _CLASSIC:
        return _classic_nonstream(parser_name, markers, text, tools, reasoning_parser)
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


def run_stream(parser_name, markers, text, tools, split, reasoning_parser=None, texts=None):
    """Feed the output in deltas chosen by `split`; rebuild the message a client would see."""
    reasoning_parser = reasoning_parser or OPTS["reasoning_parser"]
    req = make_request(tools, stream=True)
    if _CLASSIC:
        tok, tp, rp, req = _classic_parsers(parser_name, markers, reasoning_parser, req)
        proc = _ClassicStream(tok, tp, rp, req, tools)
    else:
        tok, cls = build(parser_name, markers, reasoning_parser)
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
            delta_text = tok.decode(ids, skip_special_tokens=skip_special) if texts is None else texts[gi]
            fin = "stop" if gi == len(groups) - 1 else None
            if _CLASSIC:
                d = proc.step(delta_text, ids, fin is not None)
            elif proc is not None:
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
