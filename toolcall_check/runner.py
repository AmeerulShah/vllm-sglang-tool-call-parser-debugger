"""Run every case under every delta split against one engine parser and explain each failure."""
from __future__ import annotations

import json
import traceback
from dataclasses import dataclass, field

from .cases import CASES, TOOLS
from .chunking import STRATEGIES, one_token
from . import faketok, realtok
from .formats import CANNOT, FORMATS, PARSER_NAME, SKIPPED, TOKENIZER
from .minimize import describe, minimize


def _norm(s):
    return " ".join((s or "").split())


def compare(case, got, reference_content=None):
    """What a client would get wrong, in plain words. Empty list = correct.

    `reference_content`: for text after the last call, formats disagree on whether it
    belongs in content, so a parser is held to its own non-streaming answer.
    """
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
                errs.append(f"call {i}: arguments {json.dumps(a, ensure_ascii=False)} != expected "
                            f"{json.dumps(w.args, ensure_ascii=False)}")
        except json.JSONDecodeError:
            errs.append(f"call {i}: arguments are not valid JSON: {g['arguments']!r}")
    if case.thinking is not None and _norm(got.get("reasoning")) != _norm(case.reasoning if case.thinking else ""):
        errs.append(f"reasoning {got.get('reasoning')!r}, expected {(case.reasoning if case.thinking else '')!r}")
    expected = case.before if reference_content is None else reference_content
    if reference_content is None and case.after:
        expected = case.before + " " + case.after
    if _norm(got["content"]) != _norm(expected):
        errs.append(f"content {got['content']!r}, expected {expected!r}")
    return errs


def kind(errs):
    e = " ".join(errs)
    if "crash" in e or "timed out" in e:
        return "crash or hang"
    if "tool call(s)" in e or "no name" in e:
        return "tool call dropped or extra"
    if "not valid JSON" in e:
        return "arguments not valid JSON"
    if "arguments" in e or "name '" in e:
        return "wrong arguments or name"
    if "no id" in e or "id missing" in e or 'type "function"' in e:
        return "streaming fields missing"
    if "sent" in e:
        return "name or id repeated"
    if "reasoning" in e and "content" in e:
        return "thinking and answer mixed up"
    if "reasoning" in e:
        return "thinking lost or changed"
    if "content" in e:
        return "text lost or changed"
    return "other"


SEVERITY = ["crash or hang", "tool call dropped or extra", "arguments not valid JSON", "wrong arguments or name",
            "name or id repeated", "streaming fields missing", "thinking and answer mixed up", "thinking lost or changed", "text lost or changed", "streaming and non-streaming disagree on text", "other"]


@dataclass
class Failure:
    parser: str
    case: str
    note: str
    kind: str
    mode: str                 # "non-streaming" or "streaming"
    splits_failed: list[str]  # which delta splits broke it
    splits_total: int
    model_output: str
    errors: list[str]
    deltas: list[str] = field(default_factory=list)       # minimal failing split, every delta
    shared: list[str] = field(default_factory=list)       # the deltas that carry several tokens
    one_token_ok: bool = True


def _safe(fn, *a, **kw):
    try:
        return fn(*a, **kw), None
    except Exception as e:  # a crash is a finding, not a harness error
        tb = traceback.extract_tb(e.__traceback__)[-1]
        where = getattr(e, "_where", None) or f"{tb.filename.split('/')[-1]}:{tb.lineno}"
        return None, f"crash: {type(e).__name__}: {str(e)[:160]} in {where}"


def configure(fmt_name):
    """Token boundaries and decode behaviour of the model family behind this format."""
    tk = TOKENIZER.get(fmt_name)
    try:
        faketok.set_text_splitter(realtok.SPLITTERS[tk]() if tk else None)
    except ImportError:  # e.g. mistral-common not installed: fall back to word-sized pieces
        faketok.set_text_splitter(None)
    faketok.set_skipped(SKIPPED[fmt_name] if fmt_name in SKIPPED else [])


def check_parser(engine, fmt_name, cases=CASES, strategies=STRATEGIES, tools=TOOLS, do_minimize=True,
                 render=None, extra_markers=(), label=None):
    """`engine` provides run_nonstream(parser, markers, text, tools) and run_stream(..., split)."""
    fmt, markers = FORMATS[fmt_name]
    markers = list(markers) + [m for m in extra_markers if m not in markers]
    parser = engine.parser_name(fmt_name)
    configure(fmt_name)
    cannot = CANNOT.get(fmt_name, ())
    failures, runs = [], 0
    for case in cases:
        if case.calls and ((case.before and "text-before" in cannot) or (case.after and "text-after" in cannot)):
            continue
        if len(case.calls) > 1 and "multi" in cannot:
            continue
        text = (render(case) if render else fmt(case)) + ("\n" + case.after if case.after else "")
        ns, crash = _safe(engine.run_nonstream, parser, markers, text, tools)
        runs += 1
        ref = None
        if crash:
            ns_errs = [crash]
        elif case.after:
            # Formats disagree on whether text after the last call is content. Accept either answer
            # without streaming, then hold streaming to the same answer.
            ok = _norm(ns["content"]) in (_norm(case.before), _norm(case.before + " " + case.after))
            ref = ns["content"] if ok else case.before + " " + case.after
            ns_errs = compare(case, ns, ref)
        else:
            ns_errs = compare(case, ns)
        if ns_errs:
            failures.append(Failure(label or parser, case.id, case.note, kind(ns_errs), "non-streaming", [], 1, text, ns_errs))

        by_kind = {}  # one finding per distinct failure kind, each with its own minimal split
        for s in strategies:
            got, crash = _safe(engine.run_stream, parser, markers, text, tools, s)
            runs += 1
            errs = [crash] if crash else compare(case, got, ref)
            if errs:
                k = _kind(case, errs, ref)
                by_kind.setdefault(k, [s, errs, []])[2].append(s.__name__)
        for k, (s, errs, bad) in by_kind.items():
            f = Failure(label or parser, case.id, case.note, k, "streaming", bad, len(strategies), text, errs,
                        one_token_ok="one_token" not in bad)
            if do_minimize and f.one_token_ok:
                groups = s(engine.pieces(markers, text), set(markers))

                def fails(gs, k=k):
                    got, crash = _safe(engine.run_stream, parser, markers, text, tools, lambda p, m: gs)
                    errs = [crash] if crash else compare(case, got, ref)
                    return bool(errs) and _kind(case, errs, ref) == k

                groups = minimize(fails, groups)
                got, crash = _safe(engine.run_stream, parser, markers, text, tools, lambda p, m: groups)
                f.errors = [crash] if crash else compare(case, got, ref)
                f.deltas = ["".join(g) for g in groups]
                f.shared = describe(groups)
            failures.append(f)
    return failures, runs


def _kind(case, errs, ref):
    k = kind(errs)
    if k == "text lost or changed" and case.after and ref is not None:
        return "streaming and non-streaming disagree on text"
    return k


def check_reasoning(engine, combo, cases=None, **kw):
    """A reasoning parser served together with a tool parser."""
    from .cases import REASONING_CASES
    from .formats import REASONING, THINK, render_reasoning
    rp, fmt_name, placement = REASONING[combo]
    fmt = FORMATS[fmt_name][0]
    fails, runs = [], 0
    for case in cases or REASONING_CASES:
        engine.set_request_options(reasoning_parser=rp, prompt_closed=False, prompt_think=bool(case.thinking) and placement == "prompt",
                                   chat_template_kwargs={"enable_thinking": bool(case.thinking)})
        try:
            f, r = check_parser(engine, fmt_name, cases=[case], render=lambda c: render_reasoning(placement, fmt, c),
                                extra_markers=THINK, label=combo, **kw)
        finally:
            engine.set_request_options(reasoning_parser=None, prompt_think=False, prompt_closed=False, chat_template_kwargs=None)
        fails += f
        runs += r
    return fails, runs
