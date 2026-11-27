# toolcall-check: vllm 0.20.2, `--tool-call-parser qwen3_coder`

**6 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 10 (single, text-before, two-calls, three-calls-text…) |
| 2 | Tool call dropped or extra when the server sends `<tool_call>…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (text-after) |
| 3 | Arguments not valid json when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 7 (single, text-before, three-calls-text, nested-args…) |
| 4 | Wrong arguments or name when the server sends `</tool_call>…<tool_call>… | …` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 5 | Wrong arguments or name when the server sends `<tool_call>… | … | …</tool_call> | …</tool_call>… | …<tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (three-calls-text) |
| 6 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `<tool_call>…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</parameter>\n<parameter=unit>\ncelsius\n</parameter>\n</function>\n</tool_call>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra when the server sends `<tool_call>…</tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
I will report back once it returns.
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</parameter>\n<parameter=unit>\ncelsius\n</parameter>\n</function>\n</tool_call>\nI will report back once it returns."
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.

## 3. Arguments not valid json when the server sends `…</tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "\n",
 "<function",
 "=get",
 "_weather",
 ">\n",
 "<parameter",
 "=city",
 ">\n",
 "Paris",
 "\n",
 "</",
 "parameter",
 ">\n",
 "<parameter",
 "=unit",
 ">\n",
 "celsius",
 "\n",
 "</",
 "parameter",
 ">\n</function>\n</tool_call>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris"{}'

Splits that fail: 3 of 27.

## 4. Wrong arguments or name when the server sends `</tool_call>…<tool_call>… | …` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
<tool_call>
<function=get_time>
<parameter=timezone>
Europe/Paris
</parameter>
</function>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<tool_call>",
 "\n",
 "<function",
 "=get",
 "_weather",
 ">\n",
 "<parameter",
 "=city",
 ">\n",
 "Paris",
 "\n",
 "</",
 "parameter",
 ">\n",
 "<parameter",
 "=unit",
 ">\n",
 "celsius",
 "\n",
 "</",
 "parameter",
 ">\n</function>\n",
 "</tool_call>\n<tool_call>\n<function",
 "=get_time>\n<parameter=timezone",
 ">\nEurope/Paris\n</",
 "parameter>\n</function>\n",
 "</tool_call>"
]
```

What the client gets wrong:

- call 1: arguments {} != expected {"timezone": "Europe/Paris"}

Splits that fail: 4 of 27.

## 5. Wrong arguments or name when the server sends `<tool_call>… | … | …</tool_call> | …</tool_call>… | …<tool_call>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `three-calls-text`: ).

Model output:
```text
Checking three things.
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
<tool_call>
<function=get_time>
<parameter=timezone>
UTC
</parameter>
</function>
</tool_call>
<tool_call>
<function=get_weather>
<parameter=city>
Tokyo
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Checking",
 " three",
 " things",
 ".\n",
 "<tool_call>",
 "\n",
 "<function",
 "=get",
 "_weather",
 ">\n",
 "<parameter",
 "=city",
 ">\n",
 "Paris",
 "\n",
 "</",
 "parameter",
 ">\n",
 "<parameter",
 "=unit",
 ">\n",
 "celsius",
 "\n",
 "</",
 "parameter",
 ">\n</function>\n</tool_call>",
 "\n<tool_call>\n<function=get",
 "_time>\n<parameter=timezone>\n",
 "UTC\n</parameter>\n",
 "</function>\n</tool_call>\n",
 "<tool_call>\n<function=get_weather",
 ">\n<parameter=city>\nTokyo",
 "\n</parameter>\n<parameter",
 "=unit>\ncelsius\n</",
 "parameter>\n</function>\n",
 "</tool_call>"
]
```

What the client gets wrong:

- call 2: arguments {} != expected {"city": "Tokyo", "unit": "celsius"}

Splits that fail: 1 of 27.

## 6. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
<parameter=unit>
celsius
</parameter>
</function>
</tool_call>
I will report back once it returns.
```

What the client gets wrong:

- content 'I will report back once it returns.', expected ''

Splits that fail: 22 of 27 (including one token per delta).
