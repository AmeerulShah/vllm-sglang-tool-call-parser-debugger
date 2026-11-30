"""How each model family writes tool calls: case -> exact model output text.

`markers` are the strings the model emits as single special tokens.
"""
from __future__ import annotations

import json


def _j(x):
    return json.dumps(x, ensure_ascii=False)


def hermes(case):
    s = case.before
    for c in case.calls:
        s += ("\n" if s else "") + "<tool_call>\n" + _j({"name": c.name, "arguments": c.args}) + "\n</tool_call>"
    return s


def qwen3_coder(case):
    s = case.before
    for c in case.calls:
        params = "".join(f"<parameter={k}>\n{v if isinstance(v, str) else _j(v)}\n</parameter>\n" for k, v in c.args.items())
        s += ("\n" if s else "") + f"<tool_call>\n<function={c.name}>\n{params}</function>\n</tool_call>"
    return s


def mistral(case):
    """v11+ tokenizers (Mistral Small 3.2, Magistral, Devstral): [TOOL_CALLS]name[ARGS]{json} per call."""
    return case.before + "".join(f"[TOOL_CALLS]{c.name}[ARGS]{_j(c.args)}" for c in case.calls)


def mistral_pre_v11(case):
    """Older tokenizers (Mistral 7B v0.3, Nemo): [TOOL_CALLS][{name, arguments}, ...]."""
    if not case.calls:
        return case.before
    # Mistral 7B v0.3 writes a space after the marker: "[TOOL_CALLS] [{...}]" (its tokenizer emits "▁[").
    return case.before + "[TOOL_CALLS] " + _j([{"name": c.name, "arguments": c.args} for c in case.calls])


def llama3_json(case):
    if not case.calls:
        return case.before
    return case.before + "<|python_tag|>" + "; ".join(_j({"name": c.name, "parameters": c.args}) for c in case.calls)


def _py(v):
    if v is True: return "True"
    if v is False: return "False"
    if v is None: return "None"
    if isinstance(v, str): return repr(v)
    if isinstance(v, list): return "[" + ", ".join(_py(x) for x in v) + "]"
    if isinstance(v, dict): return "{" + ", ".join(f"{_py(k)}: {_py(x)}" for k, x in v.items()) + "}"
    return repr(v)


def pythonic(case):
    if not case.calls:
        return case.before
    return case.before + "[" + ", ".join(f"{c.name}(" + ", ".join(f"{k}={_py(v)}" for k, v in c.args.items()) + ")"
                                       for c in case.calls) + "]"


def _olmo(v):
    """Olmo 3 writes Python calls but JSON literals: null/true/false."""
    if v is True: return "true"
    if v is False: return "false"
    if v is None: return "null"
    if isinstance(v, list): return "[" + ", ".join(_olmo(x) for x in v) + "]"
    if isinstance(v, dict): return "{" + ", ".join(f"{_olmo(k)}: {_olmo(x)}" for k, x in v.items()) + "}"
    return repr(v) if isinstance(v, str) else repr(v)


def olmo3(case):
    if not case.calls:
        return case.before
    return case.before + "<function_calls>\n" + "\n".join(
        f"{c.name}(" + ", ".join(f"{k}={_olmo(v)}" for k, v in c.args.items()) + ")" for c in case.calls) + \
        "\n</function_calls>"


def deepseek_v3(case):
    if not case.calls:
        return case.before
    s = case.before + "<｜tool▁calls▁begin｜>"
    for c in case.calls:
        s += f"<｜tool▁call▁begin｜>function<｜tool▁sep｜>{c.name}\n```json\n{_j(c.args)}\n```<｜tool▁call▁end｜>"
    return s + "<｜tool▁calls▁end｜>"


def deepseek_v31(case):
    if not case.calls:
        return case.before
    s = case.before + "<｜tool▁calls▁begin｜>"
    for c in case.calls:
        s += f"<｜tool▁call▁begin｜>{c.name}<｜tool▁sep｜>{_j(c.args)}<｜tool▁call▁end｜>"
    return s + "<｜tool▁calls▁end｜>"


def kimi_k2(case):
    if not case.calls:
        return case.before
    s = case.before + "<|tool_calls_section_begin|>"
    for i, c in enumerate(case.calls):
        s += f"<|tool_call_begin|>functions.{c.name}:{i}<|tool_call_argument_begin|>{_j(c.args)}<|tool_call_end|>"
    return s + "<|tool_calls_section_end|>"


def glm45(case):
    s = case.before
    for c in case.calls:
        body = "".join(f"<arg_key>{k}</arg_key>\n<arg_value>{v if isinstance(v, str) else _j(v)}</arg_value>\n"
                       for k, v in c.args.items())
        s += ("\n" if s else "") + f"<tool_call>{c.name}\n{body}</tool_call>"
    return s


def glm47(case):
    """GLM-4.7 / GLM-5: like GLM-4.5 but with no newlines between the parts."""
    s = case.before
    for c in case.calls:
        body = "".join(f"<arg_key>{k}</arg_key><arg_value>{v if isinstance(v, str) else _j(v)}</arg_value>"
                       for k, v in c.args.items())
        s += f"<tool_call>{c.name}{body}</tool_call>"
    return s


def minimax_m2(case):
    s = case.before
    if not case.calls:
        return s
    s += ("\n" if s else "") + "<minimax:tool_call>\n"
    for c in case.calls:
        params = "".join(f'<parameter name="{k}">{v if isinstance(v, str) else _j(v)}</parameter>\n'
                         for k, v in c.args.items())
        s += f'<invoke name="{c.name}">\n{params}</invoke>\n'
    return s + "</minimax:tool_call>"


Q = '<|"|>'


def _g4(v):
    if isinstance(v, str): return Q + v + Q
    if v is True: return "true"
    if v is False: return "false"
    if v is None: return "null"
    if isinstance(v, list): return "[" + ",".join(_g4(x) for x in v) + "]"
    if isinstance(v, dict): return "{" + ",".join(f"{k}:{_g4(x)}" for k, x in v.items()) + "}"
    return json.dumps(v)


def gemma4(case):
    return case.before + "".join(f"<|tool_call>call:{c.name}{_g4(c.args)}<tool_call|>" for c in case.calls)


def dsml(case, wrapper="function_calls"):
    """DeepSeek V3.2 (function_calls) / V4 (tool_calls) DSML: strings raw with string="true", other values
    as JSON with string="false"."""
    if not case.calls:
        return case.before
    s = case.before + f"<｜DSML｜{wrapper}>\n"
    for c in case.calls:
        s += f'<｜DSML｜invoke name="{c.name}">\n'
        for k, v in c.args.items():
            raw, flag = (v, "true") if isinstance(v, str) else (_j(v), "false")
            s += f'<｜DSML｜parameter name="{k}" string="{flag}">{raw}</｜DSML｜parameter>\n'
        s += "</｜DSML｜invoke>\n"
    return s + f"</｜DSML｜{wrapper}>"


def dsml_v4(case):
    return dsml(case, "tool_calls")


def jamba(case):
    if not case.calls:
        return case.before
    return case.before + "<tool_calls>[" + ", ".join(_j({"name": c.name, "arguments": c.args}) for c in case.calls) + "]</tool_calls>"


def internlm2(case):
    if not case.calls:
        return case.before
    c = case.calls[0]
    return case.before + "<|action_start|><|plugin|>" + _j({"name": c.name, "parameters": c.args}) + "<|action_end|>"


FORMATS = {
    # vLLM parser name: (renderer, special-token markers)
    "hermes": (hermes, ["<tool_call>", "</tool_call>"]),
    "qwen3_coder": (qwen3_coder, ["<tool_call>", "</tool_call>"]),
    "qwen3_xml": (qwen3_coder, ["<tool_call>", "</tool_call>"]),  # same Qwen3-Coder XML, another parser
    "mistral": (mistral, ["[TOOL_CALLS]", "[ARGS]"]),
    "mistral_pre_v11": (mistral_pre_v11, ["[TOOL_CALLS]"]),
    "llama3_json": (llama3_json, ["<|python_tag|>", "<|eom_id|>", "<|eot_id|>"]),
    "pythonic": (pythonic, []),
    "olmo3": (olmo3, ["<function_calls>", "</function_calls>"]),
    "deepseek_v3": (deepseek_v3, ["<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>",
                                  "<｜tool▁call▁end｜>", "<｜tool▁sep｜>"]),
    "deepseek_v31": (deepseek_v31, ["<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>",
                                    "<｜tool▁call▁end｜>", "<｜tool▁sep｜>"]),
    "kimi_k2": (kimi_k2, ["<|tool_calls_section_begin|>", "<|tool_calls_section_end|>", "<|tool_call_begin|>",
                          "<|tool_call_end|>", "<|tool_call_argument_begin|>"]),
    "minimax_m2": (minimax_m2, ["<minimax:tool_call>", "</minimax:tool_call>", "<think>", "</think>"]),
    "gemma4": (gemma4, ["<|tool_call>", "<tool_call|>", Q, "<|channel>", "<channel|>"]),
    "glm47": (glm47, ["<tool_call>", "</tool_call>", "<arg_key>", "</arg_key>", "<arg_value>", "</arg_value>"]),
    "deepseek_v32": (dsml, []),   # DSML tags are ordinary text in DeepSeek's vocabulary, not single tokens
    "deepseek_v4": (dsml_v4, []),
    "jamba": (jamba, ["<tool_calls>", "</tool_calls>"]),
    "internlm": (internlm2, ["<|action_start|>", "<|plugin|>", "<|action_end|>"]),
    "qwen25": (hermes, ["<tool_call>", "</tool_call>"]),  # SGLang's qwen25/qwen detector: Hermes JSON
    "glm45": (glm45, ["<tool_call>", "</tool_call>", "<arg_key>", "</arg_key>", "<arg_value>", "</arg_value>"]),
}


# Parser name used by vLLM when it differs from our format key.
PARSER_NAME = {"mistral_pre_v11": "mistral"}

# Things a format cannot express; cases needing them are skipped.
CANNOT = {
    "pythonic": {"text-before", "text-after"},      # the call list must be the whole message
    "olmo3": {"text-before", "text-after"},         # same: the <function_calls> block is the whole message
    "llama3_json": {"text-before", "text-after"},   # same: python_tag JSON is the whole message
    "internlm": {"multi"},                           # InternLM2 makes one call per turn
}

# Which tokenizer decides where text can be cut into tokens (see realtok.py). Each boundary
# used is one the model's real tokenizer also has, so a finding is never an artifact of a cut
# the model could not produce. Formats not listed use word-sized pieces.
TOKENIZER = {
    "hermes": "qwen", "qwen3_coder": "qwen", "qwen3_xml": "qwen", "qwen25": "qwen", "llama3_json": "llama3", "pythonic": "llama3",
    "deepseek_v3": "deepseek", "deepseek_v31": "deepseek",
    "mistral": "mistral-v7", "mistral_pre_v11": "mistral-v3",
    "deepseek_v32": "deepseek", "deepseek_v4": "deepseek",
}

# Markers the model's tokenizer flags "special": true (dropped when the server decodes with
# skip_special_tokens). From each model's tokenizer_config.json; every other marker is an added
# token with "special": false and always stays in the decoded text.
SKIPPED = {
    "llama3_json": ["<|python_tag|>", "<|eom_id|>", "<|eot_id|>"],          # Llama 3.1: special true
    "mistral": ["[TOOL_CALLS]", "[ARGS]"], "mistral_pre_v11": ["[TOOL_CALLS]"],  # control tokens
    "gemma4": None,  # not published per token; treated as special (vLLM's Gemma 4 parser turns skipping off)
}


# Reasoning + tool parser pairs as served: (reasoning parser, tool format, where <think> goes).
# "output": the model writes <think>…</think>. "prompt": the chat template ends the prompt with <think>,
# so the output starts inside the thinking and only </think> appears.
REASONING = {
    "qwen3+hermes": ("qwen3", "hermes", "output"),            # Qwen3 (original)
    "qwen3+qwen3_coder": ("qwen3", "qwen3_coder", "prompt"),  # Qwen3.5 / 3-2507 thinking templates
    "deepseek_v3+deepseek_v31": ("deepseek_v3", "deepseek_v31", "prompt"),  # DeepSeek V3.1 thinking mode
    "glm45+glm45": ("glm45", "glm45", "output"),
    "glm47+glm47": ("glm47", "glm47", "output"),
}
THINK = ["<think>", "</think>"]


def render_reasoning(placement, fmt, case):
    body = fmt(case)
    if not case.thinking:
        return body
    start = "<think>" if placement == "output" else ""
    sep = "\n\n" if body else ""
    return f"{start}{case.reasoning}</think>{sep}{body}"
