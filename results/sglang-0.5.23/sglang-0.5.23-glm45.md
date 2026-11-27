# toolcall-check: sglang 0.5.23, `--tool-call-parser glm45`

**4 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 2 | Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (three-calls-text) |
| 3 | Text lost or changed when the server sends `…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (text-before, three-calls-text, json-looking-text) |
| 4 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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

## 2. Tool call dropped or extra when the server sends `</tool_call>…<tool_call>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…<arg_key>…</arg_key>…<arg_value>…</arg_value>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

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
 "\n",
 "<arg_key>",
 "timezone",
 "</arg_key>",
 "\n",
 "<arg_value>",
 "UTC",
 "</arg_value>",
 "\n",
 "</tool_call>\n<tool_call>get_weather\n<arg_key>city</arg_key>\n<arg_value>Tokyo</arg_value>\n<arg_key>unit</arg_key>\n<arg_value>celsius</arg_value>\n</tool_call>"
]
```

What the client gets wrong:

- expected 3 tool call(s), got 2

Splits that fail: 1 of 27.

## 3. Text lost or changed when the server sends `…<tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.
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
 "Let",
 " me",
 " check",
 " the",
 " weather",
 " for",
 " you",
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

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 11 of 27.

## 4. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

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
