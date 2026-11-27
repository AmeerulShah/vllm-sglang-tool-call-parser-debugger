# toolcall-check: vllm 0.20.2, `--tool-call-parser mistral_pre_v11`

**4 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Crash or hang when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 10 (single, text-before, two-calls, three-calls-text…) |
| 2 | Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (text-after, two-calls, three-calls-text) |
| 3 | Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 4 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Crash or hang when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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
 "\",",
 " \"",
 "arguments",
 "\":",
 " {\"",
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
 "\"",
 "}}]"
]
```

What the client gets wrong:

- crash: IndexError: list index out of range at vllm_driver.py:89

Splits that fail: 17 of 27.

## 2. Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]
I will report back once it returns.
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
 "\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}]\nI",
 " will",
 " report",
 " back",
 " once",
 " it",
 " returns",
 "."
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0
- content ' will report back once it returns.', expected ''

Splits that fail: 1 of 27.

## 3. Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]
I will report back once it returns.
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
 "\",",
 " \"",
 "arguments",
 "\":",
 " {\"",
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
 "\"",
 "}}]\nI",
 " will",
 " report",
 " back",
 " once",
 " it",
 " returns",
 "."
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"'
- content ' will report back once it returns.', expected ''

Splits that fail: 8 of 27.

## 4. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 18 of 27 (including one token per delta).
