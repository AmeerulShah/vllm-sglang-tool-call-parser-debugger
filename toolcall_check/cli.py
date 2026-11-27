"""toolcall-check: does your serving engine return the tool calls your model actually made?

Why is my agent's tool call wrong?
    toolcall-check --server http://localhost:8000 --request failing_request.json
    toolcall-check --output raw_output.txt --parser hermes          # offline, raw model output
Is this engine version safe for my parser?
    toolcall-check --engine vllm --parser deepseek_v31
    toolcall-check --engine vllm --all                              # every parser, one table
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from .cases import CASES
from .formats import FORMATS
from .report import group, sentence, to_json, to_markdown
from .formats import REASONING
from .runner import check_parser, check_reasoning


def _engine(name, server=None):
    try:
        if name == "vllm":
            from . import vllm_driver as e
        else:
            from . import sglang_driver as e
    except ImportError as err:
        if not (err.name or "").startswith(name):
            raise
        v = f"=={server['version']}" if server and server.get("version") else ""
        sys.exit(f"toolcall-check runs {name}'s own parser code, so {name} must be importable here (no GPU needed).\n"
                 f"Easiest: run it inside your server's container, which has the exact version:\n"
                 f"  docker exec <container> sh -c 'pip install toolcall-check && toolcall-check ...'\n"
                 f"Or install it here: pip install {name}{v}")
    return e


def main(argv=None):
    ap = argparse.ArgumentParser(prog="toolcall-check", description=__doc__.splitlines()[0],
                                 epilog="\n".join(__doc__.splitlines()[2:]),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["diagnose", "check", "list"],
                    help="optional; the flags decide what runs (list = --list)")
    ap.add_argument("--engine", choices=["vllm", "sglang"], help="default: the --server's engine, else vllm")
    ap.add_argument("--parser", help="the --tool-call-parser your server uses (engine name, e.g. hermes, "
                                     "deepseekv31); with --output/--server it can be omitted or 'auto'")
    ap.add_argument("--server", metavar="URL", help="your running vLLM/SGLang server: sends --request once, as "
                                                    "your client does, and checks the raw output it produced")
    ap.add_argument("--request", metavar="FILE", help="with --server: the failing chat request body (JSON; - for stdin)")
    ap.add_argument("--api-key", metavar="KEY", default=os.environ.get("OPENAI_API_KEY"),
                    help="with --server (default: $OPENAI_API_KEY)")
    ap.add_argument("--markdown", action="store_true", help="print the full markdown report, not the summary")
    ap.add_argument("--all", action="store_true", help="check every supported parser and reasoning pair")
    ap.add_argument("--reasoning", metavar="PAIR", help="check a reasoning + tool parser pair, e.g. qwen3+hermes")
    ap.add_argument("--list", action="store_true", help="list supported parsers")
    ap.add_argument("--out", default="toolcall-check-report", help="directory for reports (markdown + json)")
    ap.add_argument("--output", metavar="FILE", help="check one real model output (raw text, special tokens kept)")
    ap.add_argument("--response", metavar="FILE",
                    help='instead of --output: the server\'s JSON response to a request sent with "return_token_ids": '
                         'true; its token ids are decoded with --tokenizer, keeping special tokens')
    ap.add_argument("--tokenizer", metavar="MODEL", help="with --response: Hugging Face model id or local path")
    ap.add_argument("--reasoning-parser", metavar="NAME", help="with --output: the reasoning parser your server uses")
    ap.add_argument("--prompt-think", action="store_true",
                    help="with --output: your chat template ends the prompt with <think> (output starts inside thinking)")
    ap.add_argument("--tools", metavar="FILE", help="the request's tools as JSON (optional, for --output)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    a.list = a.list or a.command == "list"

    server = None
    if a.server:
        from .capture import server_info
        if not a.request:
            ap.error("--server needs --request FILE (the chat request that goes wrong)")
        server = server_info(a.server, a.api_key)
        a.engine = a.engine or server["engine"]
        a.parser = a.parser or server["parser"]
        a.reasoning_parser = a.reasoning_parser or server["reasoning_parser"]
    a.engine = a.engine or "vllm"
    import logging
    logging.disable(logging.CRITICAL)  # engines log import noise and swallowed parser exceptions; reports cover them
    engine = _engine(a.engine, server)
    supported = [p for p in FORMATS if engine.supports(p)]
    pairs = [c for c in REASONING if engine.supports(REASONING[c][1]) and engine.supports_reasoning()]
    if a.list:
        print("tool parsers:    " + " ".join(dict.fromkeys(engine.parser_name(p) for p in supported)))
        print("reasoning pairs: " + " ".join(pairs))
        return 0
    if a.reasoning and a.reasoning not in pairs:
        sys.exit(f"reasoning pair {a.reasoning!r} not supported here; see --list")
    version = engine.version()

    if a.server or a.response or a.output:
        return _diagnose(a, ap, engine, version, server)
    from .ui import resolve_parser
    parsers = supported if a.all else [resolve_parser(engine, a.parser)[0]] if a.parser else []
    todo_pairs = pairs if a.all else [a.reasoning] if a.reasoning else []
    if not parsers and not todo_pairs:
        ap.error("give --server URL --request FILE, --output FILE, --parser NAME, --reasoning PAIR, or --all")
    os.makedirs(a.out, exist_ok=True)
    summary, worst = [], 0
    from .cases import REASONING_CASES
    from .formats import THINK
    jobs = [(p, lambda p=p: check_parser(engine, p), FORMATS[p][1], len(CASES)) for p in parsers] + \
           [(c, lambda c=c: check_reasoning(engine, c), list(FORMATS[REASONING[c][1]][1]) + THINK,
             len(REASONING_CASES)) for c in todo_pairs]
    for p, job, markers, n_cases in jobs:
        fails, runs = job()
        bugs = group(fails, markers)
        base = os.path.join(a.out, f"{a.engine}-{version}-{p}")
        with open(base + ".md", "w") as fh:
            fh.write(to_markdown(a.engine, version, p, bugs, runs, n_cases))
        with open(base + ".json", "w") as fh:
            json.dump(to_json(a.engine, version, p, bugs, runs, n_cases), fh, ensure_ascii=False, indent=1)
        summary.append((p, runs, bugs))
        worst = max(worst, len(bugs))
        if not a.quiet and not a.all:
            from .ui import check_summary
            print(to_markdown(a.engine, version, p, bugs, runs, n_cases) if a.markdown else
                  check_summary(a.engine, version, p, bugs, runs, n_cases, os.path.abspath(base + ".md")))
    if a.all and not a.quiet:
        print(f"{a.engine} {version}\n")
        print(f"{'parser':26s} {'result':8s} problems")
        for p, runs, bugs in summary:
            print(f"{p:26s} {'pass' if not bugs else 'FAIL':8s} " + ("; ".join(sentence(b)[:90] for b in bugs[:3]) +
                                                                  (f" (+{len(bugs) - 3} more)" if len(bugs) > 3 else "")))
    if a.all:
        print(f"\nReports: {os.path.abspath(a.out)}", file=sys.stderr)
    return 1 if worst else 0


def _diagnose(a, ap, engine, version, server):
    from .diagnose import compare_expected, diagnose, to_markdown as diag_md
    from .ui import resolve_parser, summary
    notes, server_got, server_diff, tools = [], None, None, None
    os.makedirs(a.out, exist_ok=True)
    stream_got, chunks, multi, request = None, None, 0, {}
    if a.server:
        from . import capture as C
        request = json.load(sys.stdin if a.request == "-" else open(a.request))
        tools = request.get("tools")
        model = server.get("model")
        if request.get("stream") and a.engine == "vllm":
            # Stream as the client does: the server returns the token ids of every delta, i.e. its exact chunking.
            stream_got, chunk_ids = C.capture_stream(a.server, request, a.api_key, model)
            if not chunk_ids:
                raise SystemExit("The server sent no token ids while streaming (vLLM 0.10.2+ does for "
                                 '"return_token_ids": true). Save the raw output and use --output.')
            text = C.detokenize(a.server, [i for c in chunk_ids for i in c], request.get("model") or model, a.api_key)
            chunks = C.delta_texts(a.server, chunk_ids, request.get("model") or model, a.api_key)
            multi = sum(len(c) > 1 for c in chunk_ids)
        else:
            text, resp = C.capture(a.server, request, a.api_key, model)
            server_got = C.server_result(resp)
            if request.get("stream"):  # SGLang returns no token ids while streaming: a second, streamed run
                stream_got, _ = C.capture_stream(a.server, request, a.api_key, model, token_ids=False)
                notes.append("the streamed result comes from a second request; with sampling it may differ "
                             "from the first (use temperature 0 for a like-for-like check)")
        a.output = os.path.join(a.out, "raw-output.txt")
        open(a.output, "w", encoding="utf-8").write(text)
        if server.get("version") and server["version"].split("+")[0] != str(version).split("+")[0]:
            notes.append(f"your server runs {server['engine']} {server['version']}; this replay uses the parser code "
                         f"of {a.engine} {version}. Install {a.engine}=={server['version']} here for an exact replay.")
    elif a.response:
        from .capture import raw_output_from_response, server_result
        resp = json.load(open(a.response))
        server_got = server_result(resp) if resp.get("choices") else None
        text = raw_output_from_response(resp, a.tokenizer)
        a.output = os.path.join(a.out, "raw-output.txt")
        open(a.output, "w", encoding="utf-8").write(text)
    text = (sys.stdin.read() if a.output == "-" else open(a.output, encoding="utf-8").read()).rstrip("\n")
    if a.tools:
        tools = json.load(open(a.tools))
        tools = tools.get("tools", tools) if isinstance(tools, dict) else tools
    fmt, note = resolve_parser(engine, a.parser, text)
    if note:
        notes.append(note)
    seen_reasoning = any((x or {}).get("reasoning") for x in (server_got, stream_got))
    if not a.reasoning_parser and seen_reasoning and "</think>" in text:
        a.reasoning_parser = "qwen3"
        notes.append("your server returned reasoning_content but no --reasoning-parser was given: assuming "
                     "<think>...</think> reasoning (qwen3); pass --reasoning-parser NAME for an exact check")
    if a.reasoning_parser:
        prompt_think = a.prompt_think or ("</think>" in text and not text.lstrip().startswith("<think>"))
        if prompt_think and not a.prompt_think:
            notes.append("the output has </think> without <think>: assuming the chat template opens thinking "
                         "in the prompt")
        engine.set_request_options(reasoning_parser=a.reasoning_parser, prompt_think=prompt_think,
                                   chat_template_kwargs=request.get("chat_template_kwargs") or {"enable_thinking": True})
    tc = request.get("tool_choice")
    if hasattr(engine, "parser_used") and not engine.parser_used(fmt, tc):
        print(f"With tool_choice {json.dumps(tc)}, {a.engine} {version} does not run the {engine.parser_name(fmt)} "
              f"parser: it constrains the output and reads the calls itself. This check covers the tool-call parser, "
              f"so it does not apply to this request. The raw output is saved in {a.output}.")
        return 2
    r = diagnose(engine, fmt, text, tools)
    exp = r.get("expected")
    if server_got is not None and exp:
        server_diff = compare_expected(exp, server_got, tools)
        r["server_returned"], r["server_vs_output"] = server_got, server_diff
    stream_diff, exact = None, None
    if stream_got is not None and exp:
        stream_diff = compare_expected(exp, stream_got, tools)
        r["server_streamed"], r["server_streamed_vs_output"] = stream_got, stream_diff
    if chunks:
        exact = replay_deltas(engine, r["format"], text, tools, chunks, exp)
        exact["multi_token_deltas"] = multi
        r["exact_deltas"] = exact
    md = diag_md(a.engine, version, r, text)
    base = os.path.join(a.out, f"{a.engine}-{version}-{r['parser']}-output")
    open(base + ".md", "w").write(md)
    json.dump(r, open(base + ".json", "w"), ensure_ascii=False, indent=1, default=str)
    if not a.quiet:
        print(md if a.markdown else summary(r, engine_name=a.engine, version=version, server=server,
                                            server_got=server_got, server_diff=server_diff, notes=notes,
                                            stream_got=stream_got, stream_diff=stream_diff, exact=exact,
                                            report=os.path.abspath(base + ".md")))
    bad = server_diff or stream_diff or (exact and exact["diff"])
    return 0 if "handles this output correctly" in r["verdict"] and not bad else 1


def replay_deltas(engine, fmt, text, tools, chunks, exp):
    """Replay the parser with the server's own delta boundaries."""
    from .diagnose import _markers, _safe, compare_expected, configure
    configure(fmt)
    markers = _markers(fmt)
    groups = [engine.pieces(markers, c) for c in chunks]
    got, crash = _safe(engine.run_stream, engine.parser_name(fmt), markers, text, tools, lambda p, m: groups)
    diff = [crash] if crash else (compare_expected(exp, got, tools) if exp else [])
    return {"deltas": chunks, "got": got, "diff": diff}


if __name__ == "__main__":
    sys.exit(main())
