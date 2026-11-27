# toolcall-check: sglang 0.5.23, `--tool-call-parser llama3_json`

**2 distinct problem(s)** in 224 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 2 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (single, nested-args, negative-and-float, unicode-quotes…) |

## 1. Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<|python_tag|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}; {"name": "get_time", "parameters": {"timezone": "Europe/Paris"}}
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|python_tag|>",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_weather",
 "\",",
 " \"",
 "parameters",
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
 "\"}}; {\"name\": \"get_time\", \"parameters\": {\"timezone\": \"Europe/Paris\"}}"
]
```

What the client gets wrong:

- expected 2 tool call(s), got 1

Splits that fail: 1 of 27.

## 2. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<|python_tag|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|python_tag|>",
 "{\"",
 "name",
 "\":",
 " \"",
 "get",
 "_weather",
 "\", \"parameters\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.
