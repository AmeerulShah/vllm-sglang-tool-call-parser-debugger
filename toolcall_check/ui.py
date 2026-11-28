"""Terminal output and parser-name handling for the diagnosis commands."""
from __future__ import annotations

import json
import os
import sys

from .formats import FORMATS


def _color(code):
    on = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
    return (lambda s: f"\033[{code}m{s}\033[0m") if on else (lambda s: s)


RED, GREEN, YELLOW, BOLD, DIM = _color("31;1"), _color("32;1"), _color("33;1"), _color("1"), _color("2")


def resolve_parser(engine, name, text=None):
    """The format behind the parser name the user's server uses. Accepts the engine's own name (SGLang's
    `deepseekv31`, vLLM's `mistral`) or toolcall-check's format key; "auto" picks the format the output is in.
    Returns (format, note) or exits with a helpful message."""
    supported = [f for f in FORMATS if engine.supports(f)]
    if name in (None, "auto"):
        if text is None:
            return None, None
        fmt = detect_format(engine, text)
        if not fmt and not any(m in text for f in FORMATS for m in FORMATS[f][1] if len(m) > 2):
            return None, "plain-text"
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
    if best is None:  # no call anywhere: go by the format whose markers appear (e.g. a stray <tool_call> in prose)
        counts = {f: sum(text.count(m) for m in FORMATS[f][1] if len(m) > 2) for f in FORMATS if engine.supports(f)}
        top = max(counts.values(), default=0)
        best = next((f for f, c in counts.items() if c == top), None) if top else None
    return best


def _args(c):
    a = c.get("args", c.get("arguments"))
    if isinstance(a, str):
        try:
            a = json.loads(a)
        except (json.JSONDecodeError, ValueError):
            a = " ".join(a.split())  # invalid JSON: keep it on one line
            return a if len(a) < 80 else a[:77] + "..."
    s = json.dumps(a, ensure_ascii=False)
    return s if len(s) < 80 else s[:77] + "..."


def calls_line(calls, content=None, reasoning=None):
    th = " ".join((reasoning or "").split())
    parts = [f'thinking "{th[:40]}{"..." if len(th) > 40 else ""}"'] if th else []
    parts += [f"{c.get('name')}({_args(c)})" for c in calls or []]
    text = " ".join((content or "").split())
    if text:
        parts.append(f'text "{text[:60]}{"..." if len(text) > 60 else ""}"')
    return ", ".join(parts) or "nothing (no call, no text)"


def _mark(diff, short=False):
    return GREEN("matches") if not diff else RED("wrong" if short else "wrong: " + "; ".join(diff[:2]))


def summary(r, *, engine_name, version, server=None, server_got=None, server_diff=None, notes=(), report=None,
            stream_got=None, stream_diff=None, exact=None, contract=()):
    parser_ok = "handles this output correctly" in r["verdict"]
    ok = parser_ok and not (server_diff or stream_diff or (exact and exact["diff"])) and not contract
    head = f"toolcall-check · {engine_name} {version} · --tool-call-parser {r['parser']}"
    if server and server.get("version"):
        head += f" · server {server['engine']} {server['version']}"
    L = [DIM(head), ""]
    L += [DIM(f"  note: {n}") for n in notes]
    if notes:
        L.append("")
    # The server got this response right, but the output breaks under other delta splits: a risk, not this symptom.
    latent = (not ok and stream_got is not None and not stream_diff and exact is not None and not exact["diff"]
              and not r.get("non_streaming_vs_output") and r.get("streaming"))
    confirmed = (stream_got is not None and stream_diff and exact is not None and exact["diff"]
                 and not compare_results(exact["got"], stream_got))
    causes = list(r.get("causes") or [])
    main = [c for c in causes if not c.get("note")]
    # A wrong parser or a stripped marker explains everything else: keep that as the headline.
    root_cause = bool((r.get("expected") or {}).get("format")) or "start marker" in r["verdict"]
    if root_cause:
        confirmed = False
    crashed = (stream_got is not None and stream_diff and exact is not None and exact["got"] is None
               and (exact["diff"] or [""])[0].startswith("crash"))
    if crashed and not contract:
        L.append(RED("✗ ") + BOLD(f"Your server's stream broke, and replaying its own deltas crashes {engine_name}'s "
                                  f"code the same way: {exact['diff'][0].removeprefix('crash: ')}."))
        L.append("  " + DIM("What the client got: " + "; ".join(stream_diff[:2]) + "."))
    elif contract:
        L.append(RED("✗ ") + BOLD("Your server broke the request's tool-call contract: " + "; ".join(contract) + "."))
        L.append("  " + ("The tool parser itself reads this output correctly, so the cause is request handling "
                         "(constrained decoding or response assembly)." if parser_ok else DIM("Parser: " + r["verdict"])))
        r = dict(r, advice=["Report it upstream with your request and this report; it holds the model's raw output."]
                 + [a for a in r.get("advice", []) if not a.startswith(("If you expected", "If your client"))])
    elif confirmed:
        thinking_only = r.get("reasoning_parser") and all(
            d.startswith(("reasoning_content", "the end of the thinking")) or ("</think>" in d and "call" not in d) for d in exact["diff"])
        who = f"the {r['reasoning_parser']} reasoning parser" if thinking_only else f"the {r['parser']} parser"
        L.append(RED("✗ ") + BOLD(f"Your server streamed a wrong result, and {who} causes it: "
                                  + "; ".join(exact["diff"][:2]) + "."))
        others = {e for x in r.get("streaming", []) for e in x["errors"]} - set(exact["diff"])
        if others or r.get("non_streaming_vs_output"):
            L.append("  " + DIM("All splits: " + r["verdict"]))
    elif (not ok and server_got is not None and not server_diff and stream_got is None
          and not r.get("non_streaming_vs_output") and r.get("streaming")):
        L.append(YELLOW("! ") + BOLD("Your server returned this response correctly (no streaming). If you stream "
                                     "these requests, the same output breaks:"))
        L.append("  " + r["verdict"])
    elif latent:
        L.append(YELLOW("! ") + BOLD("Your server streamed this response correctly: its deltas did not trigger a "
                                     "parser bug. But the same output breaks under other delta splits:"))
        L.append("  " + r["verdict"])
    elif ok and main:  # nothing is wrong in the server, but a named cause explains what the client got
        L.append(YELLOW("! ") + BOLD(main[0]["why"]))
        L.append("  " + DIM(r["verdict"]))
        causes = causes[1:] if causes and causes[0] is main[0] else [c for c in causes if c is not main[0]]
    elif parser_ok and (server_diff or stream_diff):  # the parser reads it right, the server still got it wrong
        d = server_diff or stream_diff
        L.append(RED("✗ ") + BOLD(f"Your server {'returned' if server_diff else 'streamed'} a wrong result: "
                                  + "; ".join(d[:2]) + "."))
        L.append("  " + DIM(f"The {r['parser']} parser reads this output correctly, so the cause is elsewhere."))
    else:
        L.append((GREEN("✓ ") if ok else RED("✗ ")) + BOLD(r["verdict"]))
    for c in causes:
        L.append("  " + (YELLOW("Note: ") if c.get("note") else BOLD("Why: ")) + c["why"])
    L.append("")
    exp = r.get("expected")
    ns = r.get("non_streaming") or {}

    def row(label, res, mark="", note=""):
        if res is None:  # the replay crashed; the reason is in the diff
            L.append(f"  {label:<26}{RED('crash')}  {mark}")
            return
        L.append(f"  {label:<26}{calls_line(res.get('calls'), res.get('content'), res.get('reasoning'))}" + (f"  [{mark}]" if mark else "")
                 + (f" {DIM(note)}" if note else ""))

    if exp:
        row("The model wrote:", exp)
    if server_got is not None:  # non-streaming: what the server returned, then the replay of the same path
        row("Your server returned:", server_got, _mark(server_diff))
        row("Replay, no streaming:", ns)
        if server_diff and not compare_results(ns, server_got):
            L.append("  → The replay gives the same result, so the verdict above explains what your client got."
                     if root_cause else
                     "  → The replay gives the same wrong result: the parser causes it, not the model or the client.")
        elif server_diff and not main:
            L.append("  → The replay differs from what your server returned: check that this engine version matches "
                     "the server's.")
    if stream_got is not None:
        row("Your server streamed:", stream_got, _mark(stream_diff, short=bool(confirmed)))
    if exact is not None:
        n, m = len(exact["deltas"]), exact.get("multi_token_deltas", 0)
        row(f"Replay, your {n} deltas:", exact["got"], _mark(exact["diff"], short=bool(confirmed)),
            f"({m} of them carried several tokens)" if m else "")
        if stream_diff and not compare_results(exact["got"], stream_got):
            L.append("  → The replay of your server's own deltas gives the same result, so the verdict above "
                     "explains what your client got." if root_cause else
                     "  → The replay of your server's own deltas gives the same wrong result: the parser causes it, "
                     "not the model or the client.")
        elif stream_diff and not exact["diff"] and not main:
            L.append("  → The replay of your server's deltas is correct, so the parser code checked here does not "
                     "explain what your server streamed: check that this engine version matches the server's.")
    if server_got is None:
        row("Replay, no streaming:", ns)
    for s_ in r.get("streaming", [])[:2]:
        trig = (" · trigger: " + " + ".join(f"`{x}`" for x in s_["shared"][:3])) if s_["shared"] else ""
        L.append(f"  {'Replay, all 27 splits:':<26}fails in {len(s_['splits_failed'])}/{s_['splits_total']}{trig}")
    if r.get("advice"):
        L += ["", BOLD("What to do:")] + [f"  • {a}" for a in r["advice"]]
    if report:
        L += ["", DIM(f"Full report (ready to attach to an issue): {report}")]
    if any(a.startswith("Report it upstream") for a in r.get("advice", [])):
        L.append(DIM("Open the issue: " + issue_url(engine_name, r)))
    return "\n".join(L)


def issue_url(engine_name, r):
    """A new-issue link on the engine's tracker, titled from the verdict; paste the report as the body."""
    from urllib.parse import quote
    repo = {"vllm": "vllm-project/vllm", "sglang": "sgl-project/sglang"}.get(engine_name, "vllm-project/vllm")
    ns_diff, st = r.get("non_streaming_vs_output") or [], r.get("streaming") or []
    if ns_diff:
        what = f"{ns_diff[0]} (without streaming)"
    elif st:
        what = st[0]["errors"][0] + (" when several tokens share a stream delta" if st[0]["one_token_ok"]
                                     else " (streaming)")
    else:
        what = r["verdict"].split(". ")[0].rstrip(".")
    what = what.replace("your text", "text")
    title = f"[Bug]: {r.get('component') or r['parser'] + ' tool parser'}: {what}"
    title = title if len(title) <= 160 else title[:157] + "..."
    return f"https://github.com/{repo}/issues/new?title={quote(title)}"


def compare_results(a, b):
    """Differences between two client-visible results (calls and content), ignoring whitespace runs."""
    if a is None or b is None:
        return ["differ"]

    def norm(x):
        return (" ".join((x.get("content") or "").split()), " ".join((x.get("reasoning") or "").split()),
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
