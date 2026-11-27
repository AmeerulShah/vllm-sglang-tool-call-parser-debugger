# toolcall-check: vllm 0.30.0, `--tool-call-parser llama3_json`

**1 distinct problem(s)** in 224 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 7 (single, two-calls, nested-args, negative-and-float…) |

## 1. Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `single`: one call, nothing else).

Model output:
```text
<|python_tag|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<|python_tag|>",
 "{\"name\": \"get_weather\", \"parameters\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.
