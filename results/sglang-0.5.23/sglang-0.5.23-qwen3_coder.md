# toolcall-check: sglang 0.5.23, `--tool-call-parser qwen3_coder`

**1 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Streaming and non-streaming disagree on text whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Streaming and non-streaming disagree on text whenever it streams, even one token at a time.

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

- content '\nI will report back once it returns.', expected ''

Splits that fail: 27 of 27 (including one token per delta).
