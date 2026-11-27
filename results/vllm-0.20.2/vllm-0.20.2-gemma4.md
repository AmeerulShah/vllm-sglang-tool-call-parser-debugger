# toolcall-check: vllm 0.20.2, `--tool-call-parser gemma4`

**8 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 6 (single, text-before, text-after, three-calls-text…) |
| 2 | Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (two-calls) |
| 3 | Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<|"|>…<|"|>…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (nested-args) |
| 4 | Tool call dropped or extra when the server sends `…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (negative-and-float, empty-args, bool-null) |
| 5 | Arguments not valid json when the server sends `<tool_call|><|tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 6 | Wrong arguments or name when the server sends `<|"|>…<tool_call|><|tool_call> | …<|"|>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 1 (three-calls-text) |
| 7 | Text lost or changed when the server sends `…<|tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 3 (text-before, three-calls-text, json-looking-text) |
| 8 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{city:<|\"|>Paris<|\"|>,unit:<|\"|>celsius<|\"|>}<tool_call|>"
]
```

What the client gets wrong:

- call 0: no id sent
- call 0: type "function" never sent
- call 0: no name
- call 0: name None, expected 'get_weather'

Splits that fail: 1 of 27.

## 2. Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|><|tool_call>call:get_time{timezone:<|"|>Europe/Paris<|"|>}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{",
 "city",
 ":",
 "<|\"|>",
 "Paris",
 "<|\"|>",
 ",",
 "unit",
 ":",
 "<|\"|>",
 "celsius",
 "<|\"|>",
 "}",
 "<tool_call|>",
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "time",
 "{timezone:<|\"|>Europe/Paris<|\"|>}<tool_call|>"
]
```

What the client gets wrong:

- call 1: no id sent
- call 1: type "function" never sent
- call 1: no name
- call 1: name None, expected 'get_time'

Splits that fail: 1 of 27.

## 3. Tool call dropped or extra when the server sends `…<|"|>…<|"|>…<|"|>…<|"|>…<|"|>…<|"|>…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<|tool_call>call:create_event{title:<|"|>Sync<|"|>,attendees:[{name:<|"|>Ana<|"|>,email:<|"|>ana@x.io<|"|>}],options:{remind:true,minutes:[5,30]}}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|tool_call>",
 "call",
 ":",
 "create",
 "_",
 "event",
 "{title:<|\"|>Sync<|\"|>,attendees:[{name:<|\"|>Ana<|\"|>,email:<|\"|>ana@x.io<|\"|>}],options:{remind:true,minutes:[5,30]}}<tool_call|>"
]
```

What the client gets wrong:

- call 0: no id sent
- call 0: type "function" never sent
- call 0: no name
- call 0: name None, expected 'create_event'

Splits that fail: 1 of 27.

## 4. Tool call dropped or extra when the server sends `…<tool_call|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
<|tool_call>call:move{dx:-3,dy:2.5,scale:-0.75,steps:0}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|tool_call>",
 "call",
 ":",
 "move",
 "{dx:-3,dy:2.5,scale:-0.75,steps:0}<tool_call|>"
]
```

What the client gets wrong:

- call 0: no id sent
- call 0: type "function" never sent
- call 0: no name
- call 0: name None, expected 'move'

Splits that fail: 1 of 27.

## 5. Arguments not valid json when the server sends `<tool_call|><|tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|><|tool_call>call:get_time{timezone:<|"|>Europe/Paris<|"|>}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{",
 "city",
 ":",
 "<|\"|>",
 "Paris",
 "<|\"|>",
 ",",
 "unit",
 ":",
 "<|\"|>",
 "celsius",
 "<|\"|>",
 "}",
 "<tool_call|><|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "time",
 "{",
 "timezone",
 ":",
 "<|\"|>",
 "Europe",
 "/",
 "Paris",
 "<|\"|>",
 "}",
 "<tool_call|>"
]
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius'

Splits that fail: 12 of 27.

## 6. Wrong arguments or name when the server sends `<|"|>…<tool_call|><|tool_call> | …<|"|>…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `three-calls-text`: ).

Model output:
```text
Checking three things.<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|><|tool_call>call:get_time{timezone:<|"|>UTC<|"|>}<tool_call|><|tool_call>call:get_weather{city:<|"|>Tokyo<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "Checking",
 " three",
 " things",
 ".",
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{",
 "city",
 ":",
 "<|\"|>",
 "Paris",
 "<|\"|>",
 ",",
 "unit",
 ":",
 "<|\"|>",
 "celsius",
 "<|\"|>",
 "}",
 "<tool_call|>",
 "<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "time",
 "{timezone:<|\"|>UTC",
 "<|\"|>}<tool_call|><|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{",
 "city",
 ":",
 "<|\"|>",
 "Tokyo",
 "<|\"|>",
 ",",
 "unit",
 ":",
 "<|\"|>",
 "celsius",
 "<|\"|>",
 "}",
 "<tool_call|>"
]
```

What the client gets wrong:

- call 1: arguments {} != expected {"timezone": "UTC"}

Splits that fail: 1 of 27.

## 7. Text lost or changed when the server sends `…<|tool_call>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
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
 ".<|tool_call>",
 "call",
 ":",
 "get",
 "_",
 "weather",
 "{",
 "city",
 ":",
 "<|\"|>",
 "Paris",
 "<|\"|>",
 ",",
 "unit",
 ":",
 "<|\"|>",
 "celsius",
 "<|\"|>",
 "}",
 "<tool_call|>"
]
```

What the client gets wrong:

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 18 of 27.

## 8. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 26 of 27 (including one token per delta).
