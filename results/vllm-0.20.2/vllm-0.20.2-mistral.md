# toolcall-check: vllm 0.20.2, `--tool-call-parser mistral`

**2 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Crash or hang whenever it streams, even one token at a time. | 11 (single, text-before, text-after, two-calls…) |
| 2 | Arguments not valid json without streaming. | 1 (text-after) |

## 1. Crash or hang whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}
```

What the client gets wrong:

- crash: IndexError: list index out of range at vllm_driver.py:89

Splits that fail: 27 of 27 (including one token per delta).

## 2. Arguments not valid json without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `text-after`: text after the call must stay in content, not leak into arguments).

Model output:
```text
[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}
I will report back once it returns.
```

What the client gets wrong:

- call 0: arguments are not valid JSON: '{"city": "Paris", "unit": "celsius"}\nI will report back once it returns.'
