"""toolcall-check: does your serving engine return the tool calls your model actually made?

    toolcall-check --engine vllm --parser deepseek_v31
    toolcall-check --engine vllm --all            # every supported parser, one summary table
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


def _engine(name):
    if name == "vllm":
        from . import vllm_driver as e
    elif name == "sglang":
        from . import sglang_driver as e
    else:
        sys.exit(f"unknown engine {name!r}; supported: vllm, sglang")
    return e


def main(argv=None):
    ap = argparse.ArgumentParser(prog="toolcall-check", description=__doc__.splitlines()[0])
    ap.add_argument("--engine", default="vllm", choices=["vllm", "sglang"])
    ap.add_argument("--parser", help="tool-call parser name as passed to the engine; see --list")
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

    engine = _engine(a.engine)
    supported = [p for p in FORMATS if engine.supports(p)]
    pairs = [c for c in REASONING if engine.supports(REASONING[c][1]) and engine.supports_reasoning()]
    if a.list:
        print("tool parsers:    " + " ".join(supported))
        print("reasoning pairs: " + " ".join(pairs))
        return 0
    if a.reasoning and a.reasoning not in pairs:
        sys.exit(f"reasoning pair {a.reasoning!r} not supported here; see --list")
    parsers = supported if a.all else [a.parser] if a.parser else []
    todo_pairs = pairs if a.all else [a.reasoning] if a.reasoning else []
    if not parsers and not todo_pairs:
        ap.error("give --parser NAME, --reasoning PAIR, --output FILE --parser NAME, or --all")
    for p in parsers:
        if p not in supported:
            sys.exit(f"parser {p!r} not supported for {a.engine}; see --list")

    import logging
    logging.disable(logging.CRITICAL)  # parsers log swallowed exceptions; the report covers them

    version = engine.version()
    if a.response:
        from .capture import raw_output_from_response
        text = raw_output_from_response(json.load(open(a.response)), a.tokenizer)
        a.output = os.path.join(a.out, "raw-output.txt")
        os.makedirs(a.out, exist_ok=True)
        open(a.output, "w", encoding="utf-8").write(text)
    if a.output:
        from .diagnose import diagnose, to_markdown as diag_md
        if len(parsers) != 1:
            ap.error("--output needs exactly one --parser (the one your server uses)")
        text = open(a.output, encoding="utf-8").read().rstrip("\n")
        tools = json.load(open(a.tools)) if a.tools else None
        if a.reasoning_parser:
            engine.set_request_options(reasoning_parser=a.reasoning_parser, prompt_think=a.prompt_think,
                                       chat_template_kwargs={"enable_thinking": True})
        r = diagnose(engine, parsers[0], text, tools)
        os.makedirs(a.out, exist_ok=True)
        md = diag_md(a.engine, version, r, text)
        base = os.path.join(a.out, f"{a.engine}-{version}-{parsers[0]}-output")
        open(base + ".md", "w").write(md)
        json.dump(r, open(base + ".json", "w"), ensure_ascii=False, indent=1, default=str)
        if not a.quiet:
            print(md)
        return 0 if "handles this output correctly" in r["verdict"] else 1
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
            print(to_markdown(a.engine, version, p, bugs, runs, n_cases))
    if a.all and not a.quiet:
        print(f"{a.engine} {version}\n")
        print(f"{'parser':26s} {'result':8s} problems")
        for p, runs, bugs in summary:
            print(f"{p:26s} {'pass' if not bugs else 'FAIL':8s} " + ("; ".join(sentence(b)[:90] for b in bugs[:3]) +
                                                                  (f" (+{len(bugs) - 3} more)" if len(bugs) > 3 else "")))
    print(f"\nReports: {os.path.abspath(a.out)}", file=sys.stderr)
    return 1 if worst else 0


if __name__ == "__main__":
    sys.exit(main())
