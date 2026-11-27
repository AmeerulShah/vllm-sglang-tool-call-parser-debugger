# toolcall-check: sglang 0.5.23, `--tool-call-parser mistral_pre_v11`

**3 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…[TOOL_CALLS]…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (text-before, json-looking-text) |
| 2 | Tool call dropped or extra whenever it streams, even one token at a time. | 2 (two-calls, three-calls-text) |
| 3 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 6 (single, text-after, nested-args, negative-and-float…) |

## 1. Tool call dropped or extra when the server sends `…[TOOL_CALLS]…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Let",
 " me",
 " check",
 " the",
 " weather",
 " for",
 " you",
 ".[TOOL_CALLS] [{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}]"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}, {"name": "get_time", "arguments": {"timezone": "Europe/Paris"}}]
```

What the client gets wrong:

- expected 2 tool call(s), got 1
- content ', {"name": "get_time", "arguments": {"timezone": "Europe/Paris"}}', expected ''

Splits that fail: 27 of 27 (including one token per delta).

## 3. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "[TOOL_CALLS]",
 " [",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_",
 "we",
 "ather",
 "\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}]"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.
