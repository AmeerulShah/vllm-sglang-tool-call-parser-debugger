"""Test cases: what the model meant, independent of any output format.

Each case targets a failure mode seen in real GitHub issues (see FINDINGS.md):
text around calls, several calls, nested or tricky arguments, empty arguments.
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Call:
    name: str
    args: dict


@dataclass
class Case:
    id: str
    calls: list[Call]
    before: str = ""          # content the model writes before the first call
    after: str = ""           # content after the last call (most formats never have it)
    reasoning: str = ""       # thinking text, for reasoning-parser runs
    thinking: bool | None = None  # reasoning cases: True = thinking on, False = thinking turned off
    note: str = ""
    tags: list[str] = field(default_factory=list)


W = Call("get_weather", {"city": "Paris", "unit": "celsius"})
CASES = [
    Case("single", [W], note="one call, nothing else"),
    Case("text-before", [W], before="Let me check the weather for you.", tags=["content"],
         note="text before the call must stay in content"),
    Case("text-after", [W], after="I will report back once it returns.", tags=["content"],
         note="text after the call must stay in content, not leak into arguments"),
    Case("two-calls", [W, Call("get_time", {"timezone": "Europe/Paris"})], tags=["multi"],
         note="both calls must come back, in order"),
    Case("three-calls-text", [W, Call("get_time", {"timezone": "UTC"}), Call("get_weather", {"city": "Tokyo", "unit": "celsius"})],
         before="Checking three things.", tags=["multi", "content"]),
    Case("nested-args", [Call("create_event", {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}],
                                               "options": {"remind": True, "minutes": [5, 30]}})],
         tags=["args"], note="nested objects and arrays"),
    Case("negative-and-float", [Call("move", {"dx": -3, "dy": 2.5, "scale": -0.75, "steps": 0})], tags=["args"],
         note="negative numbers, floats, zero"),
    Case("unicode-quotes", [Call("search", {"query": "café \"best\" 東京 🍣", "path": "C:\\data\\x"})], tags=["args"],
         note="unicode, emoji, escaped quotes and backslashes"),
    Case("empty-args", [Call("list_files", {})], tags=["args"], note="a tool that takes no parameters"),
    Case("bool-null", [Call("toggle", {"on": False, "limit": None, "ids": []})], tags=["args"],
         note="false, null and an empty list (limit is integer-or-null, so null is unambiguous in every format)"),
    Case("json-looking-text", [W], before="Here is JSON: {\"a\": 1}. Now the call.", tags=["content"],
         note="braces in prose must not be mistaken for a call"),
    Case("no-call", [], before="I can answer without tools: it is sunny in Paris.", tags=["content"],
         note="plain answer, no call"),
]

TOOLS = [
    {"type": "function", "function": {"name": n, "description": n, "parameters": {"type": "object", "properties": p}}}
    for n, p in [
        ("get_weather", {"city": {"type": "string"}, "unit": {"type": "string"}}),
        ("get_time", {"timezone": {"type": "string"}}),
        ("create_event", {"title": {"type": "string"}, "attendees": {"type": "array"}, "options": {"type": "object"}}),
        ("move", {"dx": {"type": "number"}, "dy": {"type": "number"}, "scale": {"type": "number"}, "steps": {"type": "integer"}}),
        ("search", {"query": {"type": "string"}, "path": {"type": "string"}}),
        ("list_files", {}),
        ("toggle", {"on": {"type": "boolean"}, "limit": {"type": ["integer", "null"]}, "ids": {"type": "array"}}),
    ]
]


# Reasoning cases: where thinking ends and the answer and tool calls begin.
REASONING_CASES = [
    Case("think-answer", [], before="It is sunny in Paris.", reasoning="The user wants the weather. I know it.",
         thinking=True, note="thinking, then a plain answer"),
    Case("think-call", [W], reasoning="I need the weather tool for Paris.", thinking=True,
         note="thinking, then a tool call"),
    Case("think-text-call", [W], before="Let me check.", reasoning="Use the weather tool.", thinking=True,
         note="thinking, a sentence, then a tool call"),
    Case("think-two-calls", [W, Call("get_time", {"timezone": "Europe/Paris"})],
         reasoning="Weather first, then the time.", thinking=True, note="thinking, then two calls"),
    Case("empty-think-call", [W], reasoning="", thinking=True, note="an empty thinking block, then a call"),
    Case("no-think-call", [W], thinking=False, note="thinking turned off (enable_thinking=false), then a call"),
    Case("no-think-answer", [], before="It is sunny in Paris.", thinking=False,
         note="thinking turned off, plain answer"),
]
