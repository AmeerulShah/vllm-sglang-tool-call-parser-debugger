"""Named causes: situations where the parser check alone would point at the wrong thing, or where the request,
the chat template or the model explains what the client got. Each one says why, and what to change.

Every cause here came from a real report (vLLM issue numbers in comments) and is checked on vLLM's real server in
validation/slice/.
"""
from __future__ import annotations

import os
import re


def _v(version):
    m = re.match(r"(\d+)\.(\d+)\.?(\d*)", str(version or ""))
    return tuple(int(x or 0) for x in m.groups()) if m else (0, 0, 0)


def _hermes_required_one_call(engine_name):
    """vLLM's hermes structural tag for tool_choice "required" allows no separator between calls, so the
    model can't start a second call after the first (vllm#60769). Read from the installed engine."""
    if engine_name != "vllm":
        return False
    try:
        import importlib.util
        base = os.path.dirname(importlib.util.find_spec("vllm").origin)
        src = open(os.path.join(base, "tool_parsers", "structural_tag_registry.py")).read()
    except (OSError, AttributeError, ImportError):
        return False
    for head in ("def _hermes_style_structural_tag(", '@register_vllm_structural_tag("hermes")'):
        i = src.find(head)
        if i < 0:
            continue
        start = src.find("def ", i) + 4
        body = re.split(r"\n(?=def |@)", src[start:], maxsplit=1)[0]
        if re.search(r'else:\s*suffix_tag = TagsWithSeparatorFormat\(\s*tags=[^,]+,\s*separator=""', body):
            return True
    return False


def explain(r, *, request, engine_name, version, text, server_got=None, stream_got=None, server_diff=None,
            stream_diff=None, exact=None, prompt_state=None, held=None):
    """Returns a list of {"why": str, "advice": [str], "verdict": optional replacement headline, "note": bool}."""
    out = []
    request = request or {}
    got = stream_got or server_got or {}
    exp = r.get("expected") or {}
    rp = r.get("reasoning_parser")
    tc = request.get("tool_choice")
    calls = got.get("calls") or []
    finish = got.get("finish_reason")
    diffs = list(server_diff or []) + list(stream_diff or [])
    body = text.split("</think>", 1)[-1] if rp else text

    # The model wrote malformed call markup: neither reading finds a valid call, the parser guesses one (vllm#56077).
    ns = r.get("non_streaming") or {}
    start = next((m for m in ("<tool_call>", "<function_calls>", "<|tool_call_begin|>") if m in body), None)
    if (exp and not exp.get("calls") and not exp.get("quoted") and start and not exp.get("format")
            and not exp.get("calls_in_thinking") and start in (exp.get("content") or "")
            and not (finish == "length" and body.rstrip().endswith(start))):
        snippet = " ".join(body[body.find(start):].split("</tool_call>")[0].split())
    else:
        snippet = ""
    # a call attempt (a function or a JSON name), not a marker quoted in prose, and nothing more specific found
    if snippet and re.search(r'<function=|\{\s*"name"', snippet) and "stray" not in r.get("verdict", ""):
        guessed = ", ".join(f"`{' '.join(str(c.get('name')).split())[:60]}`" for c in (ns.get("calls") or calls))
        then = (f"The {r['parser']} parser guesses {guessed} from it" if guessed else
                f"The {r['parser']} parser drops it, so the client gets no call" +
                ("" if (ns.get("content") or "").strip() else " and no text"))
        if finish != "length":
            out.append({"verdict": f"The model's output is malformed: `{snippet[:80]}` is not a valid {r['parser']} "
                                   f"tool call, so no call can be read from it. {then}; the cause is the generation, "
                                   f"not the parser.",
                        "why": "", "advice": [
                            "Check the raw output at temperature 0. If it is malformed only with speculative decoding "
                            "(ngram, MTP, EAGLE) or a quantized checkpoint, turn that off for tool calls and report it "
                            "to vLLM as a generation bug, with the raw output saved here."]})

    # The output was cut off by max_tokens (vllm#47137, vllm#35221).
    if finish == "length":
        inside_call = start and not re.search(r"</tool_call>\s*$", body.strip()) and body.rfind(start) > body.rfind("</tool_call>")
        inside_think = rp and "</think>" not in text and (exp.get("reasoning") or "").strip()
        where = ("inside a tool call, so there is no complete call to return" if inside_call else
                 "inside the thinking, before any answer" if inside_think else "before the model finished")
        out.append({"why": f"The output was cut off by `max_tokens` (finish_reason \"length\") {where}.",
                    "advice": ["Raise `max_tokens` (and any thinking budget) for tool-calling requests."]})

    # The thinking never ended and the model stopped: there is no answer (vllm#55420).
    elif (rp and "</think>" not in text and (exp.get("reasoning") or "").strip() and not (exp.get("content") or "").strip()
          and not exp.get("calls_in_thinking") and finish in (None, "stop")):
        out.append({"why": "The model ended inside its thinking: it never wrote </think>, so there is no answer and "
                           "content is empty. The server returned what the model wrote; the cause is the model, which "
                           "sampled its end-of-turn token while still thinking.",
                    "advice": ["Retry the request; if it keeps happening, lower the temperature, turn thinking off for "
                               "these turns, or set a thinking budget so the model has to close its thinking."]})

    # The template closed the thinking but the reasoning parser was not told (vllm#53284).
    if (rp and prompt_state == "closed" and "<think>" not in text and (exp.get("content") or "").strip()
            and any("not returned as content" in d or d.startswith(("reasoning_content", "the end of the thinking")) for d in
                    diffs + list(r.get("non_streaming_vs_output") or []))):
        kw = request.get("chat_template_kwargs") or {}
        if kw.get("enable_thinking") is not False:
            out.append({"why": f"Your chat template already closed the thinking (the prompt ends with "
                               f"<think></think>), but the {rp} reasoning parser only reads "
                               f"`enable_thinking` from chat_template_kwargs, so it still expects thinking and returns "
                               f"the whole answer as reasoning.",
                        "advice": ['Send `"chat_template_kwargs": {"enable_thinking": false}` whenever the template '
                                   "turns thinking off (reasoning_effort none, a /no_think tag, or tools)."]})

    # Stop strings make vLLM hold back text, so the reasoning parser sees </think>'s token before its text (vllm#38789).
    if held and stream_diff:
        stops = request.get("stop")
        out.append({"why": f"Your request sets `stop` ({stops!r}), so vLLM holds back the end of every streamed delta "
                           f"until the stream ends. The {rp or r['parser']} parser then sees a token before its text "
                           f"(here </think>) and puts it in the wrong place. Without streaming the result is right.",
                    "advice": ["Drop `stop` for streamed requests (the model's own end token already stops it), or "
                               "send them with `\"stream\": false`."]})

    # tool_choice "required" after the tools returned (vllm#36233).
    msgs = request.get("messages") or []
    if tc == "required" and calls and msgs and msgs[-1].get("role") == "tool":
        out.append({"note": True,
                    "why": 'With `tool_choice: "required"` the server has to return a tool call on every turn, also '
                           "after your tools returned, so the model can't answer in text.",
                    "advice": ['Send `tool_choice: "auto"` on the turns after tool results.']})

    # tool_choice "required" with the hermes grammar allows one call (vllm#60769).
    if (tc == "required" and len(calls) == 1 and r.get("parser") in ("hermes", "qwen25")
            and _hermes_required_one_call(engine_name)):
        out.append({"note": True,
                    "why": f'With `tool_choice: "required"`, {engine_name} {version}\'s hermes grammar allows no '
                           f"newline between calls, so the model can't write a second call: you get one call where "
                           f"it would write several (vllm#60769).",
                    "advice": ['If you need several calls in one turn, send `tool_choice: "auto"`.']})

    # tool_choice null without streaming drops the calls (vllm#63346).
    if ("tool_choice" in request and tc is None and server_got is not None and exp.get("calls")
            and not (server_got.get("calls") or [])):
        out.append({"why": f"Your request sends `tool_choice: null`. {engine_name} {version} treats that as no tool "
                           f"choice without streaming and drops the calls (streaming keeps them).",
                    "advice": ['Send `tool_choice: "auto"`, or leave the field out.']})

    # vLLM 0.16+ sends the thinking as `reasoning` only (vllm#37558).
    fields = got.get("reasoning_fields")
    if fields == ["reasoning"] and (got.get("reasoning") or "").strip():
        out.append({"note": True,
                    "why": "Your server sends the thinking in the `reasoning` field only (vLLM 0.16+ dropped "
                           "`reasoning_content`). Clients that read `reasoning_content` (Spring AI, older SDKs and UIs) "
                           "show it as empty.",
                    "advice": ["Read `reasoning` in your client, or update it to a version that does."]})
    return out
