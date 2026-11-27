# toolcall-check: sglang 0.5.23, `--reasoning-parser glm45 --tool-call-parser glm45`

**2 distinct problem(s)** in 196 runs over 7 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-two-calls) |
| 2 | Text lost or changed when the server sends `…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (think-text-call) |

## 1. Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-two-calls`: thinking, then two calls).

Model output:
```text
<think>Weather first, then the time.</think>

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
 "<think>",
 "Weather",
 " first",
 ",",
 " then",
 " the",
 " time",
 ".",
 "</think>",
 "\n\n",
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
 "</tool_call>\n<tool_call>get_time\n<arg_key>timezone</arg_key>\n<arg_value>Europe/Paris</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- expected 2 tool call(s), got 1

Splits that fail: 1 of 27.

## 2. Text lost or changed when the server sends `…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `think-text-call`: thinking, a sentence, then a tool call).

Model output:
```text
<think>Use the weather tool.</think>

Let me check.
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
 "<think>",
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
 ".\n<tool_call>",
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
 "</tool_call>"
]
```

What the client gets wrong:

- content '\n\nLet me check', expected 'Let me check.'

Splits that fail: 8 of 27.
