# toolcall-check: vllm 0.34.0, `--tool-call-parser mistral`

**1 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Arguments not valid json whenever it streams, even one token at a time. | 1 (text-after) |

## 1. Arguments not valid json whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}
I will report back once it returns.
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"}\nI will report back once it returns.'

Splits that fail: 27 of 27 (including one token per delta).
