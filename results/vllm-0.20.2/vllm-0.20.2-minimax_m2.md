# toolcall-check: vllm 0.20.2, `--tool-call-parser minimax_m2`

**2 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra whenever it streams, even one token at a time. | 11 (single, text-before, text-after, two-calls…) |
| 2 | Text lost or changed whenever it streams, even one token at a time. | 1 (no-call) |

## 1. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<minimax:tool_call>
<invoke name="get_weather">
<parameter name="city">Paris</parameter>
<parameter name="unit">celsius</parameter>
</invoke>
</minimax:tool_call>
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 27 of 27 (including one token per delta).

## 2. Text lost or changed whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `no-call`: plain answer, no call).

Model output:
```text
I can answer without tools: it is sunny in Paris.
```

What the client gets wrong:

- content '', expected 'I can answer without tools: it is sunny in Paris.'

Splits that fail: 27 of 27 (including one token per delta).
