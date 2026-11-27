# toolcall-check: vllm 0.20.2, `--tool-call-parser olmo3`

**5 distinct problem(s)** in 224 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 2 | Tool call dropped or extra without streaming. | 1 (negative-and-float) |
| 3 | Tool call dropped or extra whenever it streams, even one token at a time. | 1 (negative-and-float) |
| 4 | Arguments not valid json when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 5 (single, two-calls, nested-args, unicode-quotes…) |
| 5 | Wrong arguments or name when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 4 (single, nested-args, unicode-quotes, bool-null) |

## 1. Tool call dropped or extra when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<function_calls>
get_weather(city='Paris', unit='celsius')
get_time(timezone='Europe/Paris')
</function_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<function_calls>",
 "\n",
 "get",
 "_",
 "weather",
 "(",
 "city",
 "=",
 "'",
 "Paris",
 "'",
 ",",
 " unit",
 "=",
 "'",
 "celsius",
 "'",
 ")",
 "\n",
 "get",
 "_",
 "time",
 "(timezone='Europe/Paris')\n</function_calls>"
]
```

What the client gets wrong:

- expected 2 tool call(s), got 1
- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"}{}'

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
<function_calls>
move(dx=-3, dy=2.5, scale=-0.75, steps=0)
</function_calls>
```

What the client gets wrong:

- expected 1 tool call(s), got 0
- content '<function_calls>\nmove(dx=-3, dy=2.5, scale=-0.75, steps=0)\n</function_calls>', expected ''

## 3. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
<function_calls>
move(dx=-3, dy=2.5, scale=-0.75, steps=0)
</function_calls>
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 27 of 27 (including one token per delta).

## 4. Arguments not valid json when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<function_calls>
get_weather(city='Paris', unit='celsius')
</function_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<function_calls>",
 "\n",
 "get",
 "_",
 "weather",
 "(",
 "city",
 "=",
 "'",
 "Paris",
 "'",
 ",",
 " unit",
 "=",
 "'",
 "celsius",
 "'",
 ")\n</function_calls>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius{}'

Splits that fail: 7 of 27.

## 5. Wrong arguments or name when the server sends `…</function_calls>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<function_calls>
get_weather(city='Paris', unit='celsius')
</function_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<function_calls>",
 "\n",
 "get",
 "_",
 "weather",
 "(",
 "city",
 "=",
 "'Paris', unit='celsius')\n</function_calls>"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 4 of 27.
