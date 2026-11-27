# toolcall-check: sglang 0.5.23, `--tool-call-parser pythonic`

**2 distinct problem(s)** in 224 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra without streaming. | 1 (negative-and-float) |
| 2 | Tool call dropped or extra whenever it streams, even one token at a time. | 1 (negative-and-float) |

## 1. Tool call dropped or extra without streaming.

Workaround: stream these requests (`"stream": true`) if streaming passes for this case in the table; otherwise there is no server-side workaround, so report it upstream.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
[move(dx=-3, dy=2.5, scale=-0.75, steps=0)]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

## 2. Tool call dropped or extra whenever it streams, even one token at a time.

Workaround: `"stream": false` for tool-calling requests.

Minimal reproduction (case `negative-and-float`: negative numbers, floats, zero).

Model output:
```text
[move(dx=-3, dy=2.5, scale=-0.75, steps=0)]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 27 of 27 (including one token per delta).
