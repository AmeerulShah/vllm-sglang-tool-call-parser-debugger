"""Turn failures into distinct bugs a reader can act on."""
from __future__ import annotations

import json
import re
from collections import OrderedDict
from dataclasses import asdict

from .runner import SEVERITY


def _skeleton(delta, markers):
    """Keep markers, collapse other text to '…' so one root cause groups across cases."""
    if not markers:
        return "…"
    parts = re.split("(" + "|".join(re.escape(m) for m in sorted(markers, key=len, reverse=True)) + ")", delta)
    out = []
    for p in parts:
        if p in markers:
            out.append(p)
        elif p and (not out or out[-1] != "…"):
            out.append("…")
    return "".join(out)


def group(failures, markers):
    """Distinct bugs: same parser, same failure kind, same mode, same marker pattern in the shared delta."""
    bugs = OrderedDict()
    for f in sorted(failures, key=lambda f: SEVERITY.index(f.kind)):
        pattern = " | ".join(sorted({_skeleton(s, markers) for s in f.shared})) if f.shared else ""
        if f.mode == "streaming" and not f.one_token_ok:
            pattern = "any split"
        key = (f.parser, f.kind, f.mode, pattern)
        b = bugs.setdefault(key, {"parser": f.parser, "kind": f.kind, "mode": f.mode, "trigger": pattern,
                                  "cases": [], "example": f})
        b["cases"].append(f.case)
    return list(bugs.values())


def sentence(b):
    if b["mode"] == "non-streaming":
        when = "without streaming"
    elif b["trigger"] == "any split":
        when = "whenever it streams, even one token at a time"
    else:
        when = "when the server sends `" + b["trigger"] + "` in one stream delta (several tokens per delta: " \
               "speculative decoding / MTP, stream intervals, async scheduling)"
    return f"{b['kind'].capitalize()} {when}."


def to_markdown(engine, version, parser, bugs, runs, cases_run):
    lines = [f"# toolcall-check: {engine} {version}, `--tool-call-parser {parser}`", ""]
    if not bugs:
        lines += [f"**Pass.** {runs} runs over {cases_run} cases, every stream split: every tool call, argument "
                  "and text came back exactly as the model wrote it.", ""]
        return "\n".join(lines)
    lines += [f"**{len(bugs)} distinct problem(s)** in {runs} runs over {cases_run} cases.", "",
              "| # | What goes wrong | Cases hit |", "|---|---|---|"]
    for i, b in enumerate(bugs, 1):
        lines.append(f"| {i} | {sentence(b)} | {len(b['cases'])} ({', '.join(b['cases'][:4])}{'…' if len(b['cases']) > 4 else ''}) |")
    lines.append("")
    for i, b in enumerate(bugs, 1):
        f = b["example"]
        lines += [f"## {i}. {sentence(b)}", "",
                  f"Minimal reproduction (case `{f.case}`: {f.note}).", "",
                  "Model output:", "```text", f.model_output, "```", ""]
        if f.mode == "streaming" and f.deltas:
            lines += ["Stream deltas, in order (the server calls the parser once per delta):", "```json",
                      json.dumps(f.deltas, ensure_ascii=False, indent=1), "```", ""]
        lines += ["What the client gets wrong:", ""] + [f"- {e}" for e in f.errors] + [""]
        if f.mode == "streaming":
            lines += [f"Splits that fail: {len(f.splits_failed)} of {f.splits_total}"
                      f"{'' if f.one_token_ok else ' (including one token per delta)'}.", ""]
    return "\n".join(lines)


def to_json(engine, version, parser, bugs, runs, cases_run):
    return {"engine": engine, "version": version, "parser": parser, "runs": runs, "cases": cases_run,
            "problems": [{"summary": sentence(b), "kind": b["kind"], "mode": b["mode"], "trigger": b["trigger"],
                          "cases": b["cases"], "example": asdict(b["example"])} for b in bugs]}
