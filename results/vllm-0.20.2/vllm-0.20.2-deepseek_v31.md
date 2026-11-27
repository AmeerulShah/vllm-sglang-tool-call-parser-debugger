# toolcall-check: vllm 0.20.2, `--tool-call-parser deepseek_v31`

**7 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 11 (single, text-before, text-after, two-calls…) |
| 2 | Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (single, text-before, three-calls-text, unicode-quotes…) |
| 3 | Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 4 | Arguments not valid json when the server sends `…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (nested-args, negative-and-float, bool-null) |
| 5 | Wrong arguments or name when the server sends `<｜tool▁sep｜>… | …<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 6 | Text lost or changed when the server sends `…<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (text-before, json-looking-text) |
| 7 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>{\"city\": \"Paris\", \"unit\": \"celsius\"}<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>",
 "{\"",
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
 "\"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius'

Splits that fail: 7 of 27.

## 3. Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>get_time<｜tool▁sep｜>{"timezone": "Europe/Paris"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>",
 "{\"",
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
 "\"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>",
 "get",
 "_time",
 "<｜tool▁sep｜>",
 "{\"",
 "timezone",
 "\":",
 " \"",
 "Europe",
 "/Paris",
 "\"}",
 "<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius'

Splits that fail: 14 of 27.

## 4. Arguments not valid json when the server sends `…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>create_event<｜tool▁sep｜>{"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "create",
 "_event",
 "<｜tool▁sep｜>",
 "{\"",
 "title",
 "\":",
 " \"",
 "Sync",
 "\",",
 " \"",
 "attendees",
 "\":",
 " [{\"",
 "name",
 "\":",
 " \"",
 "Ana",
 "\",",
 " \"",
 "email",
 "\":",
 " \"",
 "ana",
 "@x",
 ".io",
 "\"}],",
 " \"",
 "options",
 "\":",
 " {\"",
 "remind",
 "\":",
 " true",
 ",",
 " \"",
 "minutes",
 "\":",
 " [",
 "5",
 ",",
 " ",
 "30",
 "]}}<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30'

Splits that fail: 17 of 27.

## 5. Wrong arguments or name when the server sends `<｜tool▁sep｜>… | …<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>get_time<｜tool▁sep｜>{"timezone": "Europe/Paris"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>",
 "{\"",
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
 "\"}",
 "<｜tool▁call▁end｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_time",
 "<｜tool▁sep｜>{\"timezone\": \"",
 "Europe/Paris\"}<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 1: arguments {} != expected {"timezone": "Europe/Paris"}

Splits that fail: 2 of 27.

## 6. Text lost or changed when the server sends `…<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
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
 ".<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>",
 "{\"",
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
 "\"}",
 "<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 7 of 27.

## 7. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 26 of 27 (including one token per delta).
