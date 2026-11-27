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
from .runner import check_parser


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
    ap.add_argument("--all", action="store_true", help="check every supported parser")
    ap.add_argument("--list", action="store_true", help="list supported parsers")
    ap.add_argument("--out", default="toolcall-check-report", help="directory for reports (markdown + json)")
    ap.add_argument("--output", metavar="FILE", help="check one real model output (raw text, special tokens kept)")
    ap.add_argument("--tools", metavar="FILE", help="the request's tools as JSON (optional, for --output)")
    ap.add_argument("--quiet", action="store_true")
    a = ap.parse_args(argv)

    engine = _engine(a.engine)
    supported = [p for p in FORMATS if engine.supports(p)]
    if a.list:
        print("\n".join(supported))
        return 0
    parsers = supported if a.all else [a.parser] if a.parser else None
    if not parsers:
        ap.error("give --parser NAME or --all")
    for p in parsers:
        if p not in supported:
            sys.exit(f"parser {p!r} not supported for {a.engine}; see --list")

    import logging
    logging.disable(logging.CRITICAL)  # parsers log swallowed exceptions; the report covers them

    version = engine.version()
    if a.output:
        from .diagnose import diagnose, to_markdown as diag_md
        if len(parsers) != 1:
            ap.error("--output needs exactly one --parser (the one your server uses)")
        text = open(a.output, encoding="utf-8").read().rstrip("\n")
        tools = json.load(open(a.tools)) if a.tools else None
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
    for p in parsers:
        fails, runs = check_parser(engine, p)
        _, markers = FORMATS[p]
        bugs = group(fails, markers)
        n_cases = sum(1 for c in CASES)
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
        print(f"{'parser':18s} {'result':8s} problems")
        for p, runs, bugs in summary:
            print(f"{p:18s} {'pass' if not bugs else 'FAIL':8s} " + ("; ".join(sentence(b)[:90] for b in bugs[:3]) +
                                                                  (f" (+{len(bugs) - 3} more)" if len(bugs) > 3 else "")))
    print(f"\nReports: {os.path.abspath(a.out)}", file=sys.stderr)
    return 1 if worst else 0


if __name__ == "__main__":
    sys.exit(main())
