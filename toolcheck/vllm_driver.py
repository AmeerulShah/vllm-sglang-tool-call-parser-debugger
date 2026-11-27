"""Drive vLLM's real parser code exactly as its OpenAI server does.

Non-streaming: `parser.parse(text, request, ...)` (serving.py).
Streaming: one `ChatStreamProcessor` per request, `step()` per delta (stream_processor.py).
"""
from __future__ import annotations

import json
import signal
import traceback
from contextlib import contextmanager

from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
from vllm.entrypoints.openai.chat_completion.stream_processor import ChatStreamProcessor
from vllm.parser.parser_manager import ParserManager

from .faketok import MarkerTokenizer


PROMPT_IDS = [0]  # the server passes the rendered prompt ids; parsers read them for reasoning state


class Timeout(Exception):
    pass


@contextmanager
def time_limit(sec):
    def h(*a):
        raise Timeout(f"no result within {sec} s (hang)")
    old = signal.signal(signal.SIGALRM, h)
    signal.alarm(sec)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def make_request(tools, stream):
    return ChatCompletionRequest(model="m", messages=[{"role": "user", "content": "hi"}], tools=tools,
                                 tool_choice="auto", stream=stream)


def build(parser_name, markers, reasoning_parser=None):
    tok = MarkerTokenizer(markers)
    cls = ParserManager.get_parser(tool_parser_name=parser_name, reasoning_parser_name=reasoning_parser,
                                   enable_auto_tools=True, tokenizer=tok)
    return tok, cls


def pieces(markers, text):
    return MarkerTokenizer(markers).tokenize_pieces(text)


def supports(fmt_name):
    from vllm.tool_parsers import ToolParserManager
    from .formats import PARSER_NAME
    name = PARSER_NAME.get(fmt_name, fmt_name)
    reg = set(getattr(ToolParserManager, "tool_parsers", {})) | set(getattr(ToolParserManager, "lazy_parsers", {}))
    return name in reg


def version():
    import vllm
    return getattr(vllm, "__version__", "unknown")


def run_nonstream(parser_name, markers, text, tools, reasoning_parser=None):
    tok, cls = build(parser_name, markers, reasoning_parser)
    req = make_request(tools, stream=False)
    p = cls(tok, req.tools)
    req = p.adjust_request(req)
    ids = tok.encode(text)
    with time_limit(10):
        reasoning, content, calls = p.parse(text, req, enable_auto_tools=True, model_output_token_ids=ids)
    return {"reasoning": reasoning or "", "content": content or "",
            "calls": [{"name": c.name, "arguments": c.arguments} for c in (calls or [])], "problems": []}


def run_stream(parser_name, markers, text, tools, split, reasoning_parser=None):
    """Feed the output in deltas chosen by `split`; rebuild the message a client would see."""
    tok, cls = build(parser_name, markers, reasoning_parser)
    req = make_request(tools, stream=True)
    p = cls(tok, req.tools)
    req = p.adjust_request(req)
    proc = ChatStreamProcessor(req, p, enable_auto_tools=True, parser_cls=cls)
    pieces = tok.tokenize_pieces(text)
    groups = split(pieces, set(markers))
    content, reasoning, calls, problems = "", "", [], []
    skip_special = getattr(req, "skip_special_tokens", True)
    with time_limit(20):
        for gi, g in enumerate(groups):
            ids = [tok.convert_tokens_to_ids(x) for x in g]
            delta_text = tok.decode(ids, skip_special_tokens=skip_special)
            fin = "stop" if gi == len(groups) - 1 else None
            step = proc.step(delta_text, ids, fin, PROMPT_IDS)
            d = step.delta
            if d is None:
                continue
            content += d.content or ""
            reasoning += d.reasoning or ""
            for tc in d.tool_calls or []:
                while len(calls) <= tc.index:
                    calls.append({"name": None, "arguments": "", "ids": 0, "names": 0})
                c = calls[tc.index]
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
