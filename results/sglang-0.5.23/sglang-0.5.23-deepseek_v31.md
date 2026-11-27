# toolcall-check: sglang 0.5.23, `--tool-call-parser deepseek_v31`

**5 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>…<｜tool▁sep｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 2 | Wrong arguments or name when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 7 (single, text-before, nested-args, negative-and-float…) |
| 3 | Wrong arguments or name when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜><｜tool▁calls▁end｜>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 4 | Text lost or changed when the server sends `…<｜tool▁calls▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (text-before, three-calls-text, json-looking-text) |
| 5 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>…<｜tool▁sep｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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
 "\"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>get_time<｜tool▁sep｜>",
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

- expected 2 tool call(s), got 1
- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius{"{"timezone{"timezone":{"timezone": "{"timezone": "Europe{"timezone": "Europe/Paris{"timezone": "Europe/Paris"}'

Splits that fail: 1 of 27.

## 2. Wrong arguments or name when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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
 "<｜tool▁sep｜>{\"city\": \"Paris\", \"unit\": \"celsius\"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 3. Wrong arguments or name when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜><｜tool▁calls▁end｜>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
I will report back once it returns.
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜tool▁calls▁begin｜>",
 "<｜tool▁call▁begin｜>",
 "get",
 "_weather",
 "<｜tool▁sep｜>{\"city\": \"Paris\", \"unit\": \"celsius\"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>\nI will report back once it returns."
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 4. Text lost or changed when the server sends `…<｜tool▁calls▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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
 ".<｜tool▁calls▁begin｜>",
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
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 18 of 27.

## 5. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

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
