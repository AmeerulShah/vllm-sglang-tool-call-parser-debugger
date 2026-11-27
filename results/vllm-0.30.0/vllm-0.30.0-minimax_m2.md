# toolcall-check: vllm 0.30.0, `--tool-call-parser minimax_m2`

**1 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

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

- content 'I will report back once it returns.', expected ''

Splits that fail: 27 of 27 (including one token per delta).
