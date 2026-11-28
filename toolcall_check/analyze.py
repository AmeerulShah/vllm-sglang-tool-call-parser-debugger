"""One raw output in, one verdict out: shared by --output/--response/--server and the watch proxy."""
from __future__ import annotations

import json
import os


def contract(request, got):
    """What the request promised about tool calls, checked against what the client received."""
    if not got:
        return []
    tc, calls, fin = request.get("tool_choice"), got.get("calls") or [], got.get("finish_reason")
    names = [c.get("name") for c in calls]
    out = []
    if tc == "required" and not calls:
        out.append('`tool_choice: "required"` was not enforced: the server returned no tool call')
    elif isinstance(tc, dict):
        want = (tc.get("function") or tc).get("name")
        if not calls:
            out.append(f"`tool_choice` names `{want}`, but the server returned no tool call")
        elif any(n != want for n in names):
            out.append(f"`tool_choice` names `{want}`, but the server returned "
                       + ", ".join(f"`{n}`" for n in names if n != want))
    elif tc == "none" and calls:
        out.append('`tool_choice: "none"`, but the server returned tool call(s) ' + ", ".join(f"`{n}`" for n in names))
    if tc == "required" or isinstance(tc, dict):  # forced calls bypass the parser: check what came back
        import json as _json
        for c in calls:
            try:
                _json.loads(c.get("arguments") or "")
            except ValueError:
                out.append(f"the forced call `{c.get('name')}` has arguments that are not valid JSON: "
                           f"{(c.get('arguments') or '')[:60]!r}")
    ids = [c.get("id") for c in calls]
    if calls and "id" in calls[0]:  # captured from the server, which assigns ids
        missing = [c.get("name") for c in calls if not c.get("id")]
        if missing:
            out.append("tool call(s) " + ", ".join(f"`{n}`" for n in missing) + " came back without an `id`, so the "
                       "client can't match the tool result to the call")
        elif len(set(ids)) < len(ids):
            out.append("several tool calls share one `id`, so the client can't tell their results apart")
    if fin == "tool_calls" and not calls:
        out.append('`finish_reason` is "tool_calls" but no tool call came back, so clients take the tool branch '
                   'and find nothing to run')
    return out


def _shown(got):
    return {k: v for k, v in got.items() if k not in ("prompt_token_ids", "reasoning_fields", "problems")}


def replay_deltas(engine, fmt, text, tools, chunks, exp, texts=None):
    """Replay the parser with the server's own delta boundaries (and, with `texts`, the delta texts the
    server's parser saw when they lag the token ids)."""
    from .diagnose import _markers, _safe, compare_expected, configure
    configure(fmt)
    markers = _markers(fmt)
    groups = [engine.pieces(markers, c) for c in chunks]
    kw = {"texts": texts} if texts else {}
    got, crash = _safe(engine.run_stream, engine.parser_name(fmt), markers, text, tools, lambda p, m: groups, **kw)
    from .diagnose import shape_issues
    diff = [crash] if crash else ((compare_expected(exp, got, tools) if exp else []) + shape_issues(got))
    return {"deltas": chunks, "got": got, "diff": diff}


def analyze(engine, engine_name, version, text, *, out, parser=None, tools=None, request=None, server=None,
            server_got=None, stream_got=None, chunks=None, multi=0, notes=None, reasoning_parser=None,
            prompt_think=False, name=None, markdown=False, prompt_state=None, held=None, version_tuple=None):
    """Returns (exit_code, result, terminal_text, report_path). exit 0: correct, 1: a problem, 2: does not apply."""
    from .diagnose import compare_expected, diagnose, to_markdown as diag_md
    from .ui import resolve_parser, summary
    notes = list(notes or [])
    request = request or {}
    broken = list(dict.fromkeys(contract(request, server_got) + contract(request, stream_got)))
    contract_text = ("\n".join(["✗ The server broke the request's tool-call contract:"] + [f"  • {b}" for b in broken]
                                + ["", "This is request handling (constrained decoding or response assembly), not the "
                                   "tool parser. Report it upstream with your request and the raw output saved here."])
                     if broken else "")
    fmt, note = resolve_parser(engine, parser, text)
    if note == "plain-text":
        short = " ".join(text.split())
        if broken:
            return 1, None, contract_text + f"\n\nThe model's raw output is plain text (\"{short[:80]}\"): the call " \
                                            f"was never forced.", None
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
        closed = prompt_state == "closed" and "<think>" not in text
        auto_think = not closed and "</think>" in text and not text.lstrip().startswith("<think>")
        if auto_think and not prompt_think and prompt_state != "open":
            notes.append("the output has </think> without <think>: assuming the chat template opens thinking "
                         "in the prompt")
        engine.set_request_options(reasoning_parser=reasoning_parser,
                                   prompt_think=not closed and (prompt_think or auto_think or prompt_state == "open"),
                                   prompt_closed=closed,
                                   chat_template_kwargs=request.get("chat_template_kwargs") or {"enable_thinking": True})
    else:
        engine.set_request_options(reasoning_parser=None, prompt_think=False, prompt_closed=False,
                                   chat_template_kwargs=request.get("chat_template_kwargs"))
    tc = request.get("tool_choice")
    if hasattr(engine, "parser_used") and not engine.parser_used(fmt, tc):
        msg = ('With `tool_choice: "none"` the server parses no tool calls, and none came back: nothing is wrong '
               "here." if tc == "none" else
               f"With tool_choice {json.dumps(tc)}, {engine_name} {version} does not run the "
               f"{engine.parser_name(fmt)} parser: it constrains the output and reads the calls itself. The server "
               f"honoured the tool_choice, and the parser check does not apply.")
        from .causes import explain
        extra = [c for c in explain({"parser": engine.parser_name(fmt), "expected": None}, request=request,
                                    engine_name=engine_name, version=version, text=text, server_got=server_got,
                                    stream_got=stream_got, prompt_state=prompt_state) if c.get("note")]
        tail = "".join(f"\n  Note: {c['why']}" for c in extra) + "".join(
            f"\n\nWhat to do:\n" + "\n".join(f"  • {a}" for c in extra for a in c["advice"]) for _ in [0] if extra)
        return (1, None, contract_text + tail, None) if broken else (2, None, msg + tail, None)
    import sys
    if sys.stderr.isatty():
        print(f"Checking the {engine.parser_name(fmt)} parser on {engine_name} {version}: no streaming, then 27 "
              f"stream splits ...", file=sys.stderr, flush=True)
    r = diagnose(engine, fmt, text, tools)
    r["contract"] = broken
    r["reasoning_parser"] = reasoning_parser
    found_diffs = list(r.get("non_streaming_vs_output") or []) + [e for x in r.get("streaming") or [] for e in x["errors"]]
    thinking = ("reasoning_content", "the end of the thinking")
    if reasoning_parser and found_diffs and not any(k in d for d in found_diffs if not d.startswith(thinking)
                                                    for k in ("call", "argument", "crash")):
        # only the split between thinking and answer is wrong: that is the reasoning parser's job
        r["verdict"] = r["verdict"].replace(f"the {r['parser']} parser", f"the {reasoning_parser} reasoning parser")
        r["component"] = f"{reasoning_parser} reasoning parser"
    exp = r.get("expected")
    server_diff = stream_diff = exact = None
    if server_got is not None and exp:
        server_diff = compare_expected(exp, server_got, tools)
        r["server_returned"], r["server_vs_output"] = _shown(server_got), server_diff
    if stream_got is not None and exp:
        from .diagnose import shape_issues
        stream_diff = compare_expected(exp, stream_got, tools) + shape_issues(stream_got)
        r["server_streamed"], r["server_streamed_vs_output"] = _shown(stream_got), stream_diff
    if chunks:
        exact = replay_deltas(engine, r["format"], text, tools, chunks, exp, texts=held)
        exact["multi_token_deltas"] = multi
        r["exact_deltas"] = exact
    from .causes import explain
    found = explain(r, request=request, engine_name=engine_name, version=version, text=text, server_got=server_got,
                    stream_got=stream_got, server_diff=server_diff, stream_diff=stream_diff, exact=exact,
                    prompt_state=prompt_state, held=held)
    for c in found:
        if c.get("verdict"):
            r["verdict_parser"], r["verdict"] = r["verdict"], c["verdict"]
    r["causes"] = [c for c in found if c.get("why")]
    r["advice"] = list(dict.fromkeys([a for c in found for a in c["advice"]] + list(r.get("advice") or [])))
    os.makedirs(out, exist_ok=True)
    md = diag_md(engine_name, version, r, text)
    base = os.path.join(out, name or f"{engine_name}-{version}-{r['parser']}-output")
    open(base + ".md", "w").write(md)
    json.dump(r, open(base + ".json", "w"), ensure_ascii=False, indent=1, default=str)
    term = md if markdown else summary(r, engine_name=engine_name, version=version, server=server,
                                       server_got=server_got, server_diff=server_diff, notes=notes,
                                       stream_got=stream_got, stream_diff=stream_diff, exact=exact,
                                       report=os.path.abspath(base + ".md"), contract=broken)
    bad = server_diff or stream_diff or (exact and exact["diff"]) or broken
    code = 0 if "handles this output correctly" in r["verdict"] and not bad else 1
    r["_server_diff"], r["_stream_diff"] = server_diff, stream_diff
    return code, r, term, base + ".md"
