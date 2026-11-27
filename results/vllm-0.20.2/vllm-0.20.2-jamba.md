# toolcall-check: vllm 0.20.2, `--tool-call-parser jamba`

**6 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…</tool_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 10 (single, text-before, two-calls, three-calls-text…) |
| 2 | Tool call dropped or extra when the server sends `…</tool_calls>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 3 | Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 8 (single, text-before, text-after, two-calls…) |
| 4 | Arguments not valid json whenever it streams, even one token at a time. | 2 (nested-args, negative-and-float) |
| 5 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (single, text-before, text-after, negative-and-float…) |
| 6 | Text lost or changed when the server sends `…<tool_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (text-before, three-calls-text, json-looking-text) |

## 1. Tool call dropped or extra when the server sends `…</tool_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_calls>[{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]</tool_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_calls>",
 "[",
 "{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}]</tool_calls>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra when the server sends `…</tool_calls>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_calls>[{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]</tool_calls>
I will report back once it returns.
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_calls>",
 "[",
 "{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}]</tool_calls>\nI will report back once it returns."
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 3. Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_calls>[{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]</tool_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_calls>",
 "[",
 "{",
 "\"",
 "name",
 "\"",
 ":",
 " \"",
 "get",
 "_",
 "weather",
 "\"",
 ",",
 " \"",
 "arguments",
 "\"",
 ":",
 " {",
 "\"",
 "city",
 "\"",
 ":",
 " \"Paris\"",
 ",",
 " \"",
 "unit",
 "\"",
 ":",
 " \"",
 "celsius",
 "\"",
 "}",
 "}",
 "]",
 "</tool_calls>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris"", "unit": "celsius{"city": "Paris", "unit": "celsius"}'

Splits that fail: 4 of 27.

## 4. Arguments not valid json whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<tool_calls>[{"name": "create_event", "arguments": {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}}]</tool_calls>
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"title": "Sync, "attendees": []{}"name": ""Ana", "email": "ana@x.io, "options": {}"remind": true, "minutes": []5, 30{"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}'

Splits that fail: 26 of 27 (including one token per delta).

## 5. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_calls>[{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]</tool_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_calls>",
 "[",
 "{",
 "\"",
 "name",
 "\"",
 ":",
 " \"",
 "get",
 "_",
 "weather",
 "\"",
 ",",
 " \"",
 "arguments",
 "\"",
 ":",
 " {\"city\": \"",
 "Paris\", \"unit\"",
 ": \"celsius\"}}",
 "]",
 "</tool_calls>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 2 of 27.

## 6. Text lost or changed when the server sends `…<tool_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<tool_calls>[{"name": "get_weather", "arguments": {"city": "Paris", "unit": "celsius"}}]</tool_calls>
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
 ".<tool_calls>",
 "[",
 "{",
 "\"",
 "name",
 "\"",
 ":",
 " \"",
 "get",
 "_",
 "weather",
 "\"",
 ",",
 " \"",
 "arguments",
 "\"",
 ":",
 " {",
 "\"",
 "city",
 "\"",
 ":",
 " \"",
 "Paris",
 "\"",
 ",",
 " \"",
 "unit",
 "\"",
 ":",
 " \"",
 "celsius",
 "\"",
 "}",
 "}",
 "]",
 "</tool_calls>"
]
```

What the client gets wrong:

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 12 of 27.
