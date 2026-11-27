# toolcall-check: vllm 0.34.0, `--tool-call-parser gemma4`

**3 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Wrong arguments or name without streaming. | 1 (nested-args) |
| 2 | Wrong arguments or name whenever it streams, even one token at a time. | 1 (nested-args) |
| 3 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Wrong arguments or name without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<|tool_call>call:create_event{title:<|"|>Sync<|"|>,attendees:[{name:<|"|>Ana<|"|>,email:<|"|>ana@x.io<|"|>}],options:{remind:true,minutes:[5,30]}}<tool_call|>
```

What the client gets wrong:

- call 0: arguments {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": "true", "minutes": ["5", "30"]}} != expected {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}

## 2. Wrong arguments or name whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<|tool_call>call:create_event{title:<|"|>Sync<|"|>,attendees:[{name:<|"|>Ana<|"|>,email:<|"|>ana@x.io<|"|>}],options:{remind:true,minutes:[5,30]}}<tool_call|>
```

What the client gets wrong:

- call 0: arguments {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": "true", "minutes": ["5", "30"]}} != expected {"title": "Sync", "attendees": [{"name": "Ana", "email": "ana@x.io"}], "options": {"remind": true, "minutes": [5, 30]}}

Splits that fail: 27 of 27 (including one token per delta).

## 3. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
I will report back once it returns.
```

What the client gets wrong:

- content 'I will report back once it returns.', expected ''

Splits that fail: 27 of 27 (including one token per delta).
