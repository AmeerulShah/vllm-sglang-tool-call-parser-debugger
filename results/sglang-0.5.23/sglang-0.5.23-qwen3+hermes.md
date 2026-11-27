# toolcall-check: sglang 0.5.23, `--reasoning-parser qwen3 --tool-call-parser hermes`

**3 distinct problem(s)** in 196 runs over 7 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 4 (think-call, think-text-call, think-two-calls, empty-think-call) |
| 2 | Wrong arguments or name when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (no-think-call) |
| 3 | Text lost or changed when the server sends `…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-two-calls) |

## 1. Tool call dropped or extra when the server sends `…<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-call`: thinking, then a tool call).

Model output:
```text
<think>I need the weather tool for Paris.</think>

<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<think>",
 "I",
 " need",
 " the",
 " weather",
 " tool",
 " for",
 " Paris",
 ".",
 "</think>",
 "\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}\n</tool_call>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Wrong arguments or name when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `no-think-call`: thinking turned off (enable_thinking=false), then a call).

Model output:
```text
<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "\n",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_weather",
 "\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}\n</tool_call>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 3. Text lost or changed when the server sends `…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-two-calls`: thinking, then two calls).

Model output:
```text
<think>Weather first, then the time.</think>

<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
<tool_call>
{"name": "get_time", "arguments": {"timezone": "Europe/Paris"}}
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<think>",
 "Weather",
 " first",
 ",",
 " then",
 " the",
 " time",
 ".",
 "</think>",
 "\n\n",
 "<tool_call>",
 "\n",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_weather",
 "\",",
 " \"",
 "arguments",
 "\":",
 " {\"",
 "city",
 "\":",
 " \"",
 "Paris",
 "\",",
 " \"",
 "unit",
 "\":",
 " \"",
 "celsius",
 "\"}}\n</tool_call>\n",
 "<tool_call>",
 "\n",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_time",
 "\",",
 " \"",
 "arguments",
 "\":",
 " {\"",
 "timezone",
 "\":",
 " \"",
 "Europe",
 "/Paris",
 "\"}}\n",
 "</tool_call>"
]
```

What the client gets wrong:

- content '\n\n\n</tool_call>\n', expected ''

Splits that fail: 20 of 27.
