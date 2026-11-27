"""Terminal output and parser-name handling for the diagnosis commands."""
from __future__ import annotations

import json
import os
import sys

from .formats import FORMATS


def _color(code):
    on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    return (lambda s: f"\033[{code}m{s}\033[0m") if on else (lambda s: s)


RED, GREEN, BOLD, DIM = _color("31;1"), _color("32;1"), _color("1"), _color("2")


def resolve_parser(engine, name, text=None):
    """The format behind the parser name the user's server uses. Accepts the engine's own name (SGLang's
    `deepseekv31`, vLLM's `mistral`) or toolcall-check's format key; "auto" picks the format the output is in.
    Returns (format, note) or exits with a helpful message."""
    supported = [f for f in FORMATS if engine.supports(f)]
    if name in (None, "auto"):
        if text is None:
            return None, None
        fmt = detect_format(engine, text)
        if not fmt:
            sys.exit("Could not tell which tool-call format this output is in. Pass --parser NAME "
                     "(the --tool-call-parser your server uses); see --list.")
        return fmt, (f"parser not given: checking --tool-call-parser {engine.parser_name(fmt)}, the format this "
                     f"output is in. Pass --parser if your server uses another.")
    if name in supported:
        return name, None
    cands = [f for f in supported if engine.parser_name(f) == name]
    if len(cands) == 1:
        return cands[0], None
    if cands:  # e.g. "mistral": v11 and pre-v11 tokenizers write different formats
        if text and any(m in text for m in ("[TOOL_CALLS] [", "[TOOL_CALLS][")):
            return "mistral_pre_v11", None
        return "mistral" if "mistral" in cands else cands[0], None
    names = sorted({engine.parser_name(f) for f in supported})
    sys.exit(f"parser {name!r} is not supported here. Supported: {' '.join(names)}")


def detect_format(engine, text):
    """Which supported format the output's tool calls are written in, by the independent reading."""
    from .reference import read
    best, score = None, 0
    for f in FORMATS:
        if not engine.supports(f):
            continue
        ref = read(f, text)
        n = len(ref["calls"]) if ref else 0
        s = n * 100 + sum(text.count(m) for m in FORMATS[f][1] if len(m) > 2)
        if n and s > score:
            best, score = f, s
    return best


def _args(c):
    a = c.get("args", c.get("arguments"))
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except (json.JSONDecodeError, ValueError):
            return a if len(a) < 80 else a[:77] + "..."
    s = json.dumps(a, ensure_ascii=False)
    return s if len(s) < 80 else s[:77] + "..."


def calls_line(calls, content=None):
    parts = [f"{c.get('name')}({_args(c)})" for c in calls or []]
    text = " ".join((content or "").split())
    if text:
        parts.append(f'text "{text[:60]}{"..." if len(text) > 60 else ""}"')
    return ", ".join(parts) or "nothing (no call, no text)"


def _mark(diff):
    return GREEN("matches") if not diff else RED("wrong: " + "; ".join(diff[:2]))


def summary(r, *, engine_name, version, server=None, server_got=None, server_diff=None, notes=(), report=None,
            stream_got=None, stream_diff=None, exact=None):
    ok = "handles this output correctly" in r["verdict"] and not (server_diff or stream_diff or (exact and exact["diff"]))
    head = f"toolcall-check · {engine_name} {version} · --tool-call-parser {r['parser']}"
    if server and server.get("version"):
        head += f" · server {server['engine']} {server['version']}"
    L = [DIM(head), ""]
    L += [DIM(f"  note: {n}") for n in notes]
    if notes:
        L.append("")
    L.append((GREEN("✓ ") if ok else RED("✗ ")) + BOLD(r["verdict"]))
    L.append("")
    exp = r.get("expected")
    if exp:
        L.append(f"  {'The model wrote:':<26}{calls_line(exp['calls'], exp.get('content'))}")
    if server_got is not None:
        L.append(f"  {'Your server returned:':<26}{calls_line(server_got['calls'], server_got.get('content'))}  "
                 f"[{_mark(server_diff)}]")
    if stream_got is not None:
        L.append(f"  {'Your server streamed:':<26}{calls_line(stream_got['calls'], stream_got.get('content'))}  "
                 f"[{_mark(stream_diff)}]")
    if exact is not None:
        n, m = len(exact["deltas"]), exact.get("multi_token_deltas", 0)
        same = stream_got is not None and not compare_results(exact["got"], stream_got)
        L.append(f"  {f'Replay, your {n} deltas:':<26}{calls_line(exact['got'].get('calls'), exact['got'].get('content'))}  "
                 f"[{_mark(exact['diff'])}]" + (f" ({m} carried several tokens)" if m else ""))
        if same and stream_diff:
            L.append("  " + BOLD("→ The replay of your server's own deltas gives the same wrong result: "
                                 "the parser causes it, not the model or the client."))
        elif stream_diff and not exact["diff"]:
            L.append("  → The replay of your server's deltas is correct, so the parser code checked here does not "
                     "explain what your server streamed: check that this engine version matches the server's.")
    ns = r.get("non_streaming") or {}
    L.append(f"  {'Replay, no streaming:':<26}{calls_line(ns.get('calls'), ns.get('content'))}")
    for s in r.get("streaming", [])[:2]:
        trig = (" · trigger: " + " + ".join(f"`{x}`" for x in s["shared"][:3])) if s["shared"] else ""
        L.append(f"  {'Replay, streaming:':<26}fails in {len(s['splits_failed'])}/{s['splits_total']} delta splits{trig}")
    if r.get("advice"):
        L += ["", BOLD("What to do:")] + [f"  • {a}" for a in r["advice"]]
    if report:
        L += ["", DIM(f"Full report (ready to attach to an issue): {report}")]
    return "\n".join(L)


def compare_results(a, b):
    """Differences between two client-visible results (calls and content), ignoring whitespace runs."""
    def norm(x):
        return (" ".join((x.get("content") or "").split()),
                [(c.get("name"), " ".join(str(c.get("arguments", "")).split())) for c in x.get("calls") or []])
    return [] if norm(a) == norm(b) else ["differ"]


def check_summary(engine_name, version, parser, bugs, runs, n_cases, report):
    from .report import advice
    L = [DIM(f"toolcall-check · {engine_name} {version} · {parser} · {runs} runs over {n_cases} cases, "
             f"27 stream splits each"), ""]
    if not bugs:
        L.append(GREEN("✓ ") + BOLD("Pass: every tool call, argument and text came back as the model wrote it."))
    else:
        L.append(RED("✗ ") + BOLD(f"{len(bugs)} problem(s)"))
        for i, b in enumerate(bugs, 1):
            if b["mode"] == "non-streaming":
                when = "without streaming"
            elif b["trigger"] == "any split":
                when = "whenever it streams"
            else:
                when = f"when `{b['trigger']}` share one delta"
            L.append(f"  {i}. {b['kind'].capitalize().replace('json', 'JSON')} {when}  " + DIM(f"({len(b['cases'])} case(s))"))
        tips = list(dict.fromkeys(advice(b) for b in bugs))
        L += ["", BOLD("What to do:")] + [f"  • {t.removeprefix('Workaround: ')[:1].upper()}{t.removeprefix('Workaround: ')[1:]}" for t in tips]
    L += ["", DIM(f"Full report, with a minimal reproduction per problem: {report}")]
    return "\n".join(L)
