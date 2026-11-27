# toolcall-check: vllm 0.20.2, `--tool-call-parser internlm`

**4 distinct problem(s)** in 280 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<|action_start|><|plugin|>…<|action_end|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (text-before, json-looking-text) |
| 2 | Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 6 (single, text-before, text-after, unicode-quotes…) |
| 3 | Arguments not valid json whenever it streams, even one token at a time. | 2 (nested-args, negative-and-float) |
| 4 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 7 (single, text-before, text-after, nested-args…) |

## 1. Tool call dropped or extra when the server sends `…<|action_start|><|plugin|>…<|action_end|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}<|action_end|>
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
 ".<|action_start|><|plugin|>{\"name\": \"get_weather\", \"parameters\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}<|action_end|>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Arguments not valid json when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}<|action_end|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|action_start|>",
 "<|plugin|>",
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
 "parameters",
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
 "<|action_end|>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris"", "unit": "celsius{"city": "Paris", "unit": "celsius"}'

Splits that fail: 3 of 27.

## 3. Arguments not valid json whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<|action_start|><|plugin|>{"name": "create_event", "parameters": {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}}<|action_end|>
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"title": "Sync, "attendees": []{}"name": ""Ana", "email": "ana@x.io, "options": {}"remind": true, "minutes": []5, 30{"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}'

Splits that fail: 26 of 27 (including one token per delta).

## 4. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}<|action_end|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|action_start|>",
 "<|plugin|>",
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
 "parameters",
 "\"",
 ":",
 " {",
 "\"",
 "city",
 "\"",
 ":",
 " \"Paris\", \"unit\": \"celsius\"}}",
 "<|action_end|>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 3 of 27.
