# toolcall-check: sglang 0.5.23, `--tool-call-parser minimax_m2`

**2 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 2 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Wrong arguments or name when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<minimax:tool_call>
<invoke name="get_weather">
<parameter name="city">Paris</parameter>
<parameter name="unit">celsius</parameter>
</invoke>
<invoke name="get_time">
<parameter name="timezone">Europe/Paris</parameter>
</invoke>
</minimax:tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<minimax:tool_call>",
 "\n",
 "<",
 "invoke",
 " name",
 "=",
 "\"",
 "get",
 "_",
 "weather",
 "\"",
 ">",
 "\n",
 "<",
 "parameter",
 " name",
 "=",
 "\"",
 "city",
 "\"",
 ">",
 "Paris",
 "<",
 "/",
 "parameter",
 ">",
 "\n",
 "<",
 "parameter",
 " name",
 "=",
 "\"",
 "unit",
 "\"",
 ">",
 "celsius",
 "<",
 "/",
 "parameter",
 ">",
 "\n",
 "<",
 "/",
 "invoke",
 ">\n<invoke name=\"get_time\">\n<parameter name=\"timezone\">Europe/Paris</parameter>",
 "\n",
 "<",
 "/",
 "invoke",
 ">",
 "\n",
 "</minimax:tool_call>"
]
```

What the client gets wrong:

- call 0: arguments {"city": "Paris", "unit": "celsius", "timezone": "Europe/Paris"} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 2. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<minimax:tool_call>
<invoke name="get_weather">
<parameter name="city">Paris</parameter>
<parameter name="unit">celsius</parameter>
</invoke>
</minimax:tool_call>
I will report back once it returns.
```

What the client gets wrong:

- content '', expected '\nI will report back once it returns.'

Splits that fail: 27 of 27 (including one token per delta).
