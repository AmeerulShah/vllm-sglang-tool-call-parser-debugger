# toolcall-check: vllm 0.20.2, `--tool-call-parser pythonic`

**6 distinct problem(s)** in 224 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 2 | Tool call dropped or extra without streaming. | 1 (negative-and-float) |
| 3 | Tool call dropped or extra whenever it streams, even one token at a time. | 1 (negative-and-float) |
| 4 | Arguments not valid json whenever it streams, even one token at a time. | 4 (single, two-calls, nested-args, unicode-quotes) |
| 5 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (single, nested-args, unicode-quotes) |
| 6 | Wrong arguments or name whenever it streams, even one token at a time. | 1 (bool-null) |

## 1. Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
[get_weather(city='Paris', unit='celsius'), get_time(timezone='Europe/Paris')]
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "[get",
 "_weather",
 "(city",
 "='",
 "Paris",
 "',",
 " unit",
 "='",
 "celsius",
 "'),",
 " get",
 "_time",
 "(timezone",
 "='Europe/Paris')]"
]
```

What the client gets wrong:

- expected 2 tool call(s), got 1
- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"}{}'

Splits that fail: 8 of 27.

## 2. Tool call dropped or extra without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
[move(dx=-3, dy=2.5, scale=-0.75, steps=0)]
```

What the client gets wrong:

- expected 1 tool call(s), got 0
- content '[move(dx=-3, dy=2.5, scale=-0.75, steps=0)]', expected ''

## 3. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
[move(dx=-3, dy=2.5, scale=-0.75, steps=0)]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 27 of 27 (including one token per delta).

## 4. Arguments not valid json whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
[get_weather(city='Paris', unit='celsius')]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius{}'

Splits that fail: 21 of 27 (including one token per delta).

## 5. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
[get_weather(city='Paris', unit='celsius')]
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "[get",
 "_weather",
 "(city",
 "='Paris', unit='celsius')]"
]
```

What the client gets wrong:

- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 6 of 27.

## 6. Wrong arguments or name whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `bool-null`: false, null and an empty list (limit is integer-or-null, so null is unambiguous in every format)).

Model output:
```text
[toggle(on=False, limit=None, ids=[])]
```

What the client gets wrong:

- call 0: arguments {} != expected {"on": false, "limit": null, "ids": []}

Splits that fail: 27 of 27 (including one token per delta).
