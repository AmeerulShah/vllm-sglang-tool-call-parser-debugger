# toolcall-check: vllm 0.34.0, `--tool-call-parser internlm`

**1 distinct problem(s)** in 280 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…<|action_start|><|plugin|>…<|action_end|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (text-before, json-looking-text) |

## 1. Tool call dropped or extra when the server sends `…<|action_start|><|plugin|>…<|action_end|>` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Paris", "unit": "celsius"}}<|action_end|>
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
 ".<|action_start|><|plugin|>{\"name\": \"get_weather\", \"parameters\": {\"city\": \"Paris\", \"unit\": \"celsius\"}}<|action_end|>"
]
```

What the client gets wrong:

- expected 1 tool call(s), got 0

Splits that fail: 1 of 27.
