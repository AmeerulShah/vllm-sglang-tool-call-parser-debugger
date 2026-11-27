# toolcall-check: sglang 0.5.23, `--tool-call-parser gemma4`

**5 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra whenever it streams, even one token at a time. | 1 (three-calls-text) |
| 2 | Wrong arguments or name without streaming. | 1 (bool-null) |
| 3 | Wrong arguments or name whenever it streams, even one token at a time. | 1 (bool-null) |
| 4 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |
| 5 | Other whenever it streams, even one token at a time. | 4 (nested-args, negative-and-float, unicode-quotes, empty-args) |

## 1. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `three-calls-text`: ).

Model output:
```text
Checking three things.<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|><|tool_call>call:get_time{timezone:<|"|>UTC<|"|>}<tool_call|><|tool_call>call:get_weather{city:<|"|>Tokyo<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
```

What the client gets wrong:

- call 0: name sent 2 times
- expected 3 tool call(s), got 2
- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"}{"city": "Tokyo", "unit": "celsius"}'

Splits that fail: 27 of 27 (including one token per delta).

## 2. Wrong arguments or name without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `bool-null`: false, null and an empty list (limit is integer-or-null, so null is unambiguous in every format)).

Model output:
```text
<|tool_call>call:toggle{on:false,limit:null,ids:[]}<tool_call|>
```

What the client gets wrong:

- call 0: arguments {"on": false, "limit": "null", "ids": []} != expected {"on": false, "limit": null, "ids": []}

## 3. Wrong arguments or name whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `bool-null`: false, null and an empty list (limit is integer-or-null, so null is unambiguous in every format)).

Model output:
```text
<|tool_call>call:toggle{on:false,limit:null,ids:[]}<tool_call|>
```

What the client gets wrong:

- tool call indexes [6] are not 0..0
- call 0: arguments {"on": false, "limit": "null", "ids": []} != expected {"on": false, "limit": null, "ids": []}

Splits that fail: 27 of 27 (including one token per delta).

## 4. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

Workaround: use one mode for tool-calling requests, the one whose text handling you want.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
<|tool_call>call:get_weather{city:<|"|>Paris<|"|>,unit:<|"|>celsius<|"|>}<tool_call|>
I will report back once it returns.
```

What the client gets wrong:

- content '\nI will report back once it returns.', expected ''

Splits that fail: 27 of 27 (including one token per delta).

## 5. Other whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `nested-args`: nested objects and arrays).

Model output:
```text
<|tool_call>call:create_event{title:<|"|>Sync<|"|>,attendees:[{name:<|"|>Ana<|"|>,email:<|"|>ana@x.io<|"|>}],options:{remind:true,minutes:[5,30]}}<tool_call|>
```

What the client gets wrong:

- tool call indexes [2] are not 0..0

Splits that fail: 27 of 27 (including one token per delta).
