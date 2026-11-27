"""toolcall-check: does your serving engine return the tool calls your model actually made?

Why is my agent's tool call wrong?
    toolcall-check --server http://localhost:8000 --request failing_request.json
    toolcall-check watch --server http://localhost:8000      # proxy on :8001 checks every tool call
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


GUIDE = """toolcall-check: why do my agent's tool calls come back wrong? (vLLM, SGLang)

Start here:
  toolcall-check demo                                     see it diagnose a real bug report
  toolcall-check --server URL --request request.json      check one failing request on your server
  toolcall-check watch --server URL                       proxy that checks every tool call your agent makes
  toolcall-check --output raw.txt [--parser NAME]         check a raw model output, offline
  toolcall-check --parser NAME                            is this engine version safe for my parser?

request.json is the chat request body your agent sends: model, messages, tools, stream.
More: toolcall-check --help"""


def _load(path, what, as_json=True):
    """Read a user-supplied file, with a plain message instead of a traceback when it's wrong."""
    try:
        f = sys.stdin if path == "-" else open(path, encoding="utf-8")
        return json.load(f) if as_json else f.read()
    except FileNotFoundError:
        sys.exit(f"{what} not found: {path}")
    except json.JSONDecodeError as e:
        sys.exit(f"{what} is not valid JSON ({path}, line {e.lineno} column {e.colno}): {e.msg}")


def _demo(a):
    """Run the diagnosis on a real bug report's model output (vllm#53284), shipped with the package."""
    import os.path
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "examples")
    print("Demo: a real report, vllm#53284. Qwen3.8 served with --reasoning-parser qwen3; the chat template switched "
          "thinking off (reasoning_effort none), and the agent gets an empty answer.\n", file=sys.stderr)
    return _main(["--engine", a.engine or "vllm", "--output", os.path.join(here, "answer-returned-as-thinking.txt"),
                  "--parser", "qwen3_coder", "--reasoning-parser", "qwen3", "--thinking-off",
                  "--tools", os.path.join(here, "answer-returned-as-thinking.tools.json"), "--out", a.out])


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
    import urllib.error
    try:
        return _main(argv)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:500]
        sys.exit(f"The server answered {e.code} to {e.url}: {body}")
    except urllib.error.URLError as e:
        sys.exit(f"Can't reach the server: {e.reason}")


def _main(argv=None):
    ap = argparse.ArgumentParser(prog="toolcall-check", description=__doc__.splitlines()[0],
                                 epilog="\n".join(__doc__.splitlines()[2:]),
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", nargs="?", choices=["diagnose", "check", "list", "watch", "demo"],
                    help="watch: a proxy that checks every tool call your agent makes (needs --server); "
                         "the others are optional, the flags decide what runs")
    ap.add_argument("--port", type=int, default=8001, help="with watch: the port your agent connects to")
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
    ap.add_argument("--thinking-off", action="store_true",
                    help="with --output: your chat template switched thinking off in the prompt (<think></think>); "
                         "--server reads this from the server")
    ap.add_argument("--tools", metavar="FILE", help="the request's tools as JSON (optional, for --output)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)
    a.list = a.list or a.command == "list"
    if not (a.list or a.command in ("watch", "demo") or a.server or a.output or a.response or a.parser
            or a.reasoning or a.all):
        print(GUIDE)  # before importing the engine, which takes seconds
        return 2
    if a.command == "demo":
        return _demo(a)

    server = None
    if a.server:
        from .capture import server_info
        if not a.request and a.command != "watch":
            ap.error("--server needs --request FILE (the chat request that goes wrong), or the watch command")
        server = server_info(a.server, a.api_key)
        if not server["engine"] and not server["model"]:
            sys.exit(f"Can't reach a vLLM or SGLang server at {a.server} (no answer on /version, /model_info or "
                     f"/v1/models). Check the URL and port.")
        if not server["engine"]:
            print(f"note: {a.server} answers like an OpenAI-compatible server but not like vLLM or SGLang "
                  f"(no /version or /model_info). Assuming {a.engine or 'vllm'}; pass --engine if that's wrong.\n",
                  file=sys.stderr)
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

    if a.command == "watch":
        if not a.server:
            ap.error("watch needs --server URL (the server your agent uses now)")
        if server.get("version") and server["version"].split("+")[0] != str(version).split("+")[0]:
            print(f"note: your server runs {server['engine']} {server['version']}; the checks use {a.engine} "
                  f"{version}'s parser code. Install {a.engine}=={server['version']} here for exact replays.\n")
        from .watch import run
        return run(a, engine, version, server)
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
        if sys.stderr.isatty():
            print(f"Checking {p} on {a.engine} {version}: {n_cases} cases x 28 ways ...", file=sys.stderr, flush=True)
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
    notes, server_got, tools = [], None, None
    os.makedirs(a.out, exist_ok=True)
    stream_got, chunks, multi, request, prompt_state, held = None, None, 0, {}, None, None
    if a.server:
        from . import capture as C
        request = _load(a.request, "Request file")
        request = {**request, **(request.pop("extra_body", None) or {})}  # OpenAI SDK's extra_body goes in the body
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
            if C.stop_hold(request):  # stop strings: the server's parser saw each delta's text late
                held = C.held_texts(chunks, C.stop_hold(request))
        else:
            text, resp = C.capture(a.server, request, a.api_key, model)
            server_got = C.server_result(resp)
            if request.get("stream"):  # SGLang returns no token ids while streaming: a second, streamed run
                stream_got, _ = C.capture_stream(a.server, request, a.api_key, model, token_ids=False)
                notes.append("the streamed result comes from a second request; with sampling it may differ "
                             "from the first (use temperature 0 for a like-for-like check)")
        a.output = os.path.join(a.out, "raw-output.txt")
        open(a.output, "w", encoding="utf-8").write(text)
        got = stream_got or server_got or {}
        prompt_state = C.prompt_state(a.server, got.get("prompt_token_ids"), request.get("model") or model, a.api_key)
        if server.get("version") and server["version"].split("+")[0] != str(version).split("+")[0]:
            notes.append(f"your server runs {server['engine']} {server['version']}; this replay uses the parser code "
                         f"of {a.engine} {version}. Install {a.engine}=={server['version']} here for an exact replay.")
    elif a.response:
        from .capture import raw_output_from_response, server_result
        resp = _load(a.response, "Response file")
        server_got = server_result(resp) if resp.get("choices") else None
        text = raw_output_from_response(resp, a.tokenizer)
        a.output = os.path.join(a.out, "raw-output.txt")
        open(a.output, "w", encoding="utf-8").write(text)
    text = _load(a.output, "Output file", as_json=False).rstrip("\n")
    if a.tools:
        tools = _load(a.tools, "Tools file")
        tools = tools.get("tools", tools) if isinstance(tools, dict) else tools
    from .analyze import analyze
    code, r, term, _ = analyze(engine, a.engine, version, text, out=a.out, parser=a.parser, tools=tools,
                               request=request, server=server, server_got=server_got, stream_got=stream_got,
                               chunks=chunks, multi=multi, notes=notes, reasoning_parser=a.reasoning_parser,
                               prompt_think=a.prompt_think, markdown=a.markdown, held=held,
                               prompt_state=prompt_state or ("closed" if a.thinking_off else None))
    if not a.quiet or code == 2:
        saved = f" The raw output is saved in {a.output}."
        print(term if code != 2 else (term.replace("\n", saved + "\n", 1) if "\n" in term else term + saved))
    return code


if __name__ == "__main__":
    sys.exit(main())
