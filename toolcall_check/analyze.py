"""One raw output in, one verdict out: shared by --output/--response/--server and the watch proxy."""
from __future__ import annotations

import json
import os


def replay_deltas(engine, fmt, text, tools, chunks, exp):
    """Replay the parser with the server's own delta boundaries."""
    from .diagnose import _markers, _safe, compare_expected, configure
    configure(fmt)
    markers = _markers(fmt)
    groups = [engine.pieces(markers, c) for c in chunks]
    got, crash = _safe(engine.run_stream, engine.parser_name(fmt), markers, text, tools, lambda p, m: groups)
    diff = [crash] if crash else (compare_expected(exp, got, tools) if exp else [])
    return {"deltas": chunks, "got": got, "diff": diff}


def analyze(engine, engine_name, version, text, *, out, parser=None, tools=None, request=None, server=None,
            server_got=None, stream_got=None, chunks=None, multi=0, notes=None, reasoning_parser=None,
            prompt_think=False, name=None, markdown=False):
    """Returns (exit_code, result, terminal_text, report_path). exit 0: correct, 1: a problem, 2: does not apply."""
    from .diagnose import compare_expected, diagnose, to_markdown as diag_md
    from .ui import resolve_parser, summary
    notes = list(notes or [])
    request = request or {}
    fmt, note = resolve_parser(engine, parser, text)
    if note == "plain-text":
        short = " ".join(text.split())
        return 1, None, (f"✗ The model wrote no tool call: its output is plain text (\"{short[:80]}"
                         f"{'...' if len(short) > 80 else ''}\"). The server's parser has nothing to parse, so the "
                         f"cause is the prompt, the chat template or the model, not the server.\n\nWhat to do:\n"
                         f"  • Check that the chat template renders your tools (the model's official template).\n"
                         f"  • Try `tool_choice: \"required\"` to force a call."), None
    if note:
        notes.append(note)
    if not reasoning_parser and any((x or {}).get("reasoning") for x in (server_got, stream_got)) and "</think>" in text:
        reasoning_parser = "qwen3"
        notes.append("your server returned reasoning_content but no --reasoning-parser was given: assuming "
                     "<think>...</think> reasoning (qwen3); pass --reasoning-parser NAME for an exact check")
    if reasoning_parser:
        auto_think = "</think>" in text and not text.lstrip().startswith("<think>")
        if auto_think and not prompt_think:
            notes.append("the output has </think> without <think>: assuming the chat template opens thinking "
                         "in the prompt")
        engine.set_request_options(reasoning_parser=reasoning_parser, prompt_think=prompt_think or auto_think,
                                   chat_template_kwargs=request.get("chat_template_kwargs") or {"enable_thinking": True})
    else:
        engine.set_request_options(reasoning_parser=None, prompt_think=False,
                                   chat_template_kwargs=request.get("chat_template_kwargs"))
    tc = request.get("tool_choice")
    if hasattr(engine, "parser_used") and not engine.parser_used(fmt, tc):
        msg = (f"With tool_choice {json.dumps(tc)}, {engine_name} {version} does not run the "
               f"{engine.parser_name(fmt)} parser: it constrains the output and reads the calls itself. This check "
               f"covers the tool-call parser, so it does not apply to this request.")
        return 2, None, msg, None
    r = diagnose(engine, fmt, text, tools)
    r["reasoning_parser"] = reasoning_parser
    exp = r.get("expected")
    server_diff = stream_diff = exact = None
    if server_got is not None and exp:
        server_diff = compare_expected(exp, server_got, tools)
        r["server_returned"], r["server_vs_output"] = server_got, server_diff
    if stream_got is not None and exp:
        stream_diff = compare_expected(exp, stream_got, tools)
        r["server_streamed"], r["server_streamed_vs_output"] = stream_got, stream_diff
    if chunks:
        exact = replay_deltas(engine, r["format"], text, tools, chunks, exp)
        exact["multi_token_deltas"] = multi
        r["exact_deltas"] = exact
    os.makedirs(out, exist_ok=True)
    md = diag_md(engine_name, version, r, text)
    base = os.path.join(out, name or f"{engine_name}-{version}-{r['parser']}-output")
    open(base + ".md", "w").write(md)
    json.dump(r, open(base + ".json", "w"), ensure_ascii=False, indent=1, default=str)
    term = md if markdown else summary(r, engine_name=engine_name, version=version, server=server,
                                       server_got=server_got, server_diff=server_diff, notes=notes,
                                       stream_got=stream_got, stream_diff=stream_diff, exact=exact,
                                       report=os.path.abspath(base + ".md"))
    bad = server_diff or stream_diff or (exact and exact["diff"])
    code = 0 if "handles this output correctly" in r["verdict"] and not bad else 1
    r["_server_diff"], r["_stream_diff"] = server_diff, stream_diff
    return code, r, term, base + ".md"
