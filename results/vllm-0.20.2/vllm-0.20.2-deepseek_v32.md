# toolcall-check: vllm 0.20.2, `--tool-call-parser deepseek_v32`

**2 distinct problem(s)** in 336 runs over 12 cases.

| # | What goes wrong | Cases hit |
|---|---|---|
| 1 | Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (two-calls, three-calls-text) |
| 2 | Text lost or changed when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling). | 2 (text-before, json-looking-text) |

## 1. Tool call dropped or extra when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `two-calls`: both calls must come back, in order).

Model output:
```text
<｜DSML｜function_calls>
<｜DSML｜invoke name="get_weather">
<｜DSML｜parameter name="city" string="true">Paris</｜DSML｜parameter>
<｜DSML｜parameter name="unit" string="true">celsius</｜DSML｜parameter>
</｜DSML｜invoke>
<｜DSML｜invoke name="get_time">
<｜DSML｜parameter name="timezone" string="true">Europe/Paris</｜DSML｜parameter>
</｜DSML｜invoke>
</｜DSML｜function_calls>
```

Stream deltas, in order (the server calls the parser once per delta):
```json
[
 "<｜",
 "DSML",
 "｜",
 "function",
 "_calls",
 ">\n",
 "<｜",
 "DSML",
 "｜",
 "invoke",
 " name",
 "=\"",
 "get",
 "_weather",
 "\">\n",
 "<｜",
 "DSML",
 "｜",
 "parameter",
 " name",
 "=\"",
 "city",
 "\"",
 " string",
 "=\"",
 "true",
 "\">",
 "Paris",
 "</｜",
 "DSML",
 "｜",
 "parameter",
 ">\n",
 "<｜",
 "DSML",
 "｜",
 "parameter",
 " name",
 "=\"",
 "unit",
 "\"",
 " string",
 "=\"",
 "true",
 "\">",
 "celsius",
 "</｜",
 "DSML",
 "｜",
 "parameter",
 ">\n",
 "</｜",
 "DSML",
 "｜",
 "invoke",
 ">\n<｜DSML｜invoke name=\"get_time\">\n<｜DSML｜parameter name=\"timezone\" string=\"true\">Europe/Paris</｜DSML｜parameter>\n</｜DSML｜invoke>\n</｜DSML｜function_calls>"
]
```

What the client gets wrong:

- call 0: no id sent
- call 0: type "function" never sent
- call 0: no name
- call 0: name None, expected 'get_weather'
- call 0: arguments {} != expected {"city": "Paris", "unit": "celsius"}

Splits that fail: 1 of 27.

## 2. Text lost or changed when the server sends `…` in one stream delta (several tokens per delta: speculative decoding / MTP, stream intervals, async scheduling).

Workaround: `"stream": false`, or stream one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.

Minimal reproduction (case `text-before`: text before the call must stay in content).

Model output:
```text
Let me check the weather for you.<｜DSML｜function_calls>
<｜DSML｜invoke name="get_weather">
<｜DSML｜parameter name="city" string="true">Paris</｜DSML｜parameter>
<｜DSML｜parameter name="unit" string="true">celsius</｜DSML｜parameter>
</｜DSML｜invoke>
</｜DSML｜function_calls>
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
 ".<｜DSML｜function_calls>\n<｜DSML｜invoke name=\"get_weather\">\n<｜DSML｜parameter name=\"city\" string=\"true\">Paris</｜DSML｜parameter>\n<｜DSML｜parameter name=\"unit\" string=\"true\">celsius</｜DSML｜parameter>\n</｜DSML｜invoke>\n</｜DSML｜function_calls>"
]
```

What the client gets wrong:

- content 'Let me check the weather for you', expected 'Let me check the weather for you.'

Splits that fail: 1 of 27.
