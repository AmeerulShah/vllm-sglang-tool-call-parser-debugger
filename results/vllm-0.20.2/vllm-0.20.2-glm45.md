# toolcall-check: vllm 0.20.2, `--tool-call-parser glm45`

**7 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 2 | Tool call dropped or extra when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (three-calls-text) |
| 3 | Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 4 (single, text-before, unicode-quotes, json-looking-text) |
| 4 | Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 5 | Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (nested-args, bool-null) |
| 6 | Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (negative-and-float) |
| 7 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Paris</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
<tool_call>get_time
<arg_key>timezone</arg_key>
<arg_value>Europe/Paris</arg_value>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "get",
 "_",
 "weather",
 "\n<arg_key>city</arg_key>\n<arg_value>Paris</arg_value>\n<arg_key>unit</arg_key>\n<arg_value>celsius</arg_value>\n</tool_call>\n<tool_call>get_time\n<arg_key>timezone</arg_key>\n<arg_value>Europe/Paris</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- call 0: no id sent
- call 0: type "function" never sent
- call 0: no name
- call 0: name None, expected 'get_weather'
- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}
- call 1: arguments {} != expected {"timezone": "Europe/Paris"}

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `three-calls-text`: ).

Model output:
```text
Checking three things.
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Paris</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
<tool_call>get_time
<arg_key>timezone</arg_key>
<arg_value>UTC</arg_value>
</tool_call>
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Tokyo</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Checking",
 " three",
 " things",
 ".",
 "\n",
 "<tool_call>",
 "get",
 "_",
 "weather",
 "\n",
 "<arg_key>",
 "city",
 "</arg_key>",
 "\n",
 "<arg_value>",
 "Paris",
 "</arg_value>",
 "\n",
 "<arg_key>",
 "unit",
 "</arg_key>",
 "\n",
 "<arg_value>",
 "celsius",
 "</arg_value>",
 "\n",
 "</tool_call>",
 "\n",
 "<tool_call>",
 "get",
 "_",
 "time",
 "\n<arg_key>timezone</arg_key>\n<arg_value>UTC</arg_value>\n</tool_call>\n<tool_call>get_weather\n<arg_key>city</arg_key>\n<arg_value>Tokyo</arg_value>\n<arg_key>unit</arg_key>\n<arg_value>celsius</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- call 1: no id sent
- call 1: type "function" never sent
- call 1: no name
- call 1: name None, expected 'get_time'
- call 1: arguments {} != expected {"timezone": "UTC"}
- call 2: arguments {} != expected {"city": "Tokyo", "unit": "celsius"}

Splits that fail: 1 of 27.

## 3. Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Paris</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "get",
 "_",
 "weather",
 "\n<arg_key>city</arg_key>\n<arg_value>Paris</arg_value>\n<arg_key>unit</arg_key>\n<arg_value>celsius</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 4. Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Paris</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
I will report back once it returns.
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "get",
 "_",
 "weather",
 "\n<arg_key>city</arg_key>\n<arg_value>Paris</arg_value>\n<arg_key>unit</arg_key>\n<arg_value>celsius</arg_value>\n</tool_call>\nI will report back once it returns."
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 5. Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<tool_call>create_event
<arg_key>title</arg_key>
<arg_value>Sync</arg_value>
<arg_key>attendees</arg_key>
<arg_value>[{"name": "Ana", "email": "ana@x.io"}]</arg_value>
<arg_key>options</arg_key>
<arg_value>{"remind": true, "minutes": [5, 30]}</arg_value>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "create",
 "_",
 "event",
 "\n<arg_key>title</arg_key>\n<arg_value>Sync</arg_value>\n<arg_key>attendees</arg_key>\n<arg_value>[{\"name\": \"Ana\", \"email\": \"ana@x.io\"}]</arg_value>\n<arg_key>options</arg_key>\n<arg_value>{\"remind\": true, \"minutes\": [5, 30]}</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}

Splits that fail: 1 of 27.

## 6. Wrong arguments or name when the server sends `…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
<tool_call>move
<arg_key>dx</arg_key>
<arg_value>-3</arg_value>
<arg_key>dy</arg_key>
<arg_value>2.5</arg_value>
<arg_key>scale</arg_key>
<arg_value>-0.75</arg_value>
<arg_key>steps</arg_key>
<arg_value>0</arg_value>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "move",
 "\n<arg_key>dx</arg_key>\n<arg_value>-3</arg_value>\n<arg_key>dy</arg_key>\n<arg_value>2.5</arg_value>\n<arg_key>scale</arg_key>\n<arg_value>-0.75</arg_value>\n<arg_key>steps</arg_key>\n<arg_value>0</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"dx": -3, "dy": 2.5, "scale": -0.75, "steps": 0}

Splits that fail: 1 of 27.

## 7. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>get_weather
<arg_key>city</arg_key>
<arg_value>Paris</arg_value>
<arg_key>unit</arg_key>
<arg_value>celsius</arg_value>
</tool_call>
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 26 of 27 (including one token per delta).
