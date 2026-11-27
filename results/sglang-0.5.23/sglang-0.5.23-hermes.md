# toolcall-check: sglang 0.5.23, `--tool-call-parser hermes`

**5 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 4 (text-before, two-calls, three-calls-text, json-looking-text) |
| 2 | Wrong arguments or name when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (single, nested-args, negative-and-float, unicode-quotes…) |
| 3 | Wrong arguments or name when the server sends `…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 4 | Text lost or changed when the server sends `</tool_call>…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 5 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `…<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.
<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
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
 ".\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}\n</tool_call>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Wrong arguments or name when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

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

## 3. Wrong arguments or name when the server sends `…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
I will report back once it returns.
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
 "\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}\n</tool_call>\nI will report back once it returns."
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 4. Text lost or changed when the server sends `</tool_call>…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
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
 "\"}}\n",
 "</tool_call>\n<tool_call>",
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

- content '</tool_call>\n', expected ''

Splits that fail: 20 of 27.

## 5. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>
{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}
</tool_call>
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 26 of 27 (including one token per delta).
