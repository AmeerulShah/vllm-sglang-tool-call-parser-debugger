# toolcall-check: sglang 0.5.23, `--tool-call-parser mistral`

**2 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…[TOOL_CALLS]…[ARGS]…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 4 (text-before, two-calls, three-calls-text, json-looking-text) |
| 2 | Streaming and non-streaming disagree on text when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `…[TOOL_CALLS]…[ARGS]…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}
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
 ".[TOOL_CALLS]get_weather[ARGS]{\"city\": \"Paris\", \"unit\": \"celsius\"}"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Streaming and non-streaming disagree on text when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}
I will report back once it returns.
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "[TOOL_CALLS]",
 "get",
 "_",
 "we",
 "ather",
 "[ARGS]",
 "{\"",
 "city",
 "\":",
 " \"",
 "Par",
 "is",
 "\",",
 " \"",
 "unit",
 "\":",
 " \"",
 "c",
 "els",
 "ius",
 "\"}\nI will report back once it returns."
]
```

What the client gets wrong:

- content '', expected 'I will report back once it returns.'

Splits that fail: 1 of 27.
