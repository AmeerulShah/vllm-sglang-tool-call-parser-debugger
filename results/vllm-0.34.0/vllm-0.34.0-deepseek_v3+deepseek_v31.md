# toolcall-check: vllm 0.34.0, `--reasoning-parser deepseek_v3 --tool-call-parser deepseek_v31`

**4 distinct problem(s)** in 196 runs over 7 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (think-call, think-text-call, think-two-calls, empty-think-call…) |
| 2 | Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-two-calls) |
| 3 | Wrong arguments or name when the server sends `<｜tool▁sep｜>… | …<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-two-calls) |
| 4 | Text lost or changed when the server sends `…<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-text-call) |

## 1. Tool call dropped or extra when the server sends `<｜tool▁sep｜>…<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-call`: thinking, then a tool call).

Model output:
```text
I need the weather tool for Paris.</think>

<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "I",
 " need",
 " the",
 " weather",
 " tool",
 " for",
 " Paris",
 ".",
 "</think>",
 "\n\n",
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

## 2. Arguments not valid json when the server sends `…<｜tool▁call▁end｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-two-calls`: thinking, then two calls).

Model output:
```text
Weather first, then the time.</think>

<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>get_time<｜tool▁sep｜>{"timezone": "Europe/Paris"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Weather",
 " first",
 ",",
 " then",
 " the",
 " time",
 ".",
 "</think>",
 "\n\n",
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

Splits that fail: 11 of 27.

## 3. Wrong arguments or name when the server sends `<｜tool▁sep｜>… | …<｜tool▁call▁end｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-two-calls`: thinking, then two calls).

Model output:
```text
Weather first, then the time.</think>

<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁call▁begin｜>get_time<｜tool▁sep｜>{"timezone": "Europe/Paris"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Weather",
 " first",
 ",",
 " then",
 " the",
 " time",
 ".",
 "</think>",
 "\n\n",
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
 "<｜tool▁sep｜>{\"timezone",
 "\": \"Europe/Paris\"}<｜tool▁call▁end｜>",
 "<｜tool▁calls▁end｜>"
]
```

What the client gets wrong:

- call 1: arguments {} != expected {"timezone": "Europe/Paris"}

Splits that fail: 1 of 27.

## 4. Text lost or changed when the server sends `…<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-text-call`: thinking, a sentence, then a tool call).

Model output:
```text
Use the weather tool.</think>

Let me check.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{"city": "Paris", "unit": "celsius"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Use",
 " the",
 " weather",
 " tool",
 ".",
 "</think>",
 "\n\n",
 "Let",
 " me",
 " check",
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

- content '\n\nLet me check', expected 'Let me check.'

Splits that fail: 11 of 27.
