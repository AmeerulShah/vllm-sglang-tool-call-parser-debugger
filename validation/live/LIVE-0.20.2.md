# `--server` against vLLM 0.20.2's real server

Same scenarios as LIVE.md.

### correct call, no streaming
expected: correct · exit 0

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✓ The hermes parser handles this output correctly, with and without streaming, under all 27 delta splits.

  The model wrote:          get_weather({"city": "Paris"}), text "Sure, let me check."
  Your server returned:     get_weather({"city": "Paris"}), text "Sure, let me check."  [matches]
  Replay, no streaming:     get_weather({"city": "Paris"}), text "Sure, let me check."

What to do:
  • If your client still sees a problem, look at the request (tool_choice, chat template) or the client, not the parser.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
```

### correct call, 4 tokens per step (as with MTP)
expected: correct · exit 0

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✓ The hermes parser handles this output correctly, with and without streaming, under all 27 delta splits.

  The model wrote:          get_weather({"city": "Paris"}), text "Sure, let me check."
  Your server streamed:     get_weather({"city": "Paris"}), text "Sure, let me check."  [matches]
  Replay, your 7 deltas:    get_weather({"city": "Paris"}), text "Sure, let me check."  [matches] (7 of them carried several tokens)
  Replay, no streaming:     get_weather({"city": "Paris"}), text "Sure, let me check."

What to do:
  • If your client still sees a problem, look at the request (tool_choice, chat template) or the client, not the parser.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
```

### text after the call, no streaming
expected: text lost · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✗ Without streaming, the hermes parser gets this output wrong: your text 'Done.' is not returned as content (content: ''). Streaming gives the same wrong result.

  The model wrote:          get_weather({"city": "Paris"}), text "Done."
  Your server returned:     get_weather({"city": "Paris"})  [wrong: your text 'Done.' is not returned as content (content: '')]
  Replay, no streaming:     get_weather({"city": "Paris"})
  → The replay gives the same wrong result: the parser causes it, not the model or the client.

What to do:
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20hermes%20tool%20parser%3A%20text%20%27Done.%27%20is%20not%20returned%20as%20content%20%28content%3A%20%27%27%29%20%28without%20streaming%29
```

### vllm#65242: key after arguments, streamed
expected: streamed arguments invalid · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the hermes parser causes it: call 0 (`f`) arguments are not valid JSON: '{"a": 1}, "name": "f"'.

  The model wrote:          f({"a": 1})
  Your server streamed:     f({"a": 1}, "name": "f")  [wrong]
  Replay, your 18 deltas:   f({"a": 1}, "name": "f")  [wrong]
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     f({"a": 1})
  Replay, all 27 splits:    fails in 27/27

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20hermes%20tool%20parser%3A%20call%200%20%28%60f%60%29%20arguments%20are%20not%20valid%20JSON%3A%20%27%7B%22a%22%3A%201%7D%2C%20%22name%22%3A%20%22f%22%27%20%28streaming%29
```

### vllm#63309: stray <tool_call> in prose, streamed
expected: streamed text cut · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✗ Your server broke the request's tool-call contract: `finish_reason` is "tool_calls" but no tool call came back, so clients take the tool branch and find nothing to run.
  Parser: With streaming, at any delta size, the hermes parser gets it wrong: your text 'The literal <tool_call> tag opens a call. Done.' is not returned as content (content: 'The literal').

  The model wrote:          text "The literal <tool_call> tag opens a call. Done."
  Your server streamed:     text "The literal"  [wrong]
  Replay, your 30 deltas:   text "The literal"  [wrong]
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     text "The literal <tool_call> tag opens a call. Done."
  Replay, all 27 splits:    fails in 27/27

What to do:
  • Report it upstream with your request and this report; it holds the model's raw output.
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20hermes%20tool%20parser%3A%20text%20%27The%20literal%20%3Ctool_call%3E%20tag%20opens%20a%20call.%20Done.%27%20is%20not%20returned%20as%20content%20%28content%3A%20%27The%20literal%27%29%20%28streaming%29
```

### vllm#65774: repeated parameter, streamed
expected: streamed arguments invalid · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser qwen3_coder · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser qwen3_coder, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`Bash`) arguments repeat the key(s) `command` (duplicate JSON members; strict clients reject them).
  All splits: With streaming, at any delta size, the qwen3_coder parser gets it wrong: call 0 (`Bash`) arguments repeat the key(s) `command` (duplicate JSON members; strict clients reject them); the call to `Bash` is lost (1 written, 0 returned) (+1 more in the report).

  The model wrote:          Bash({"command": "Examine the file", "description": "Check it"})
  Your server streamed:     Bash({"command": "Examine the file", "description": "Check it"})  [wrong]
  Replay, your 155 deltas:  Bash({"command": "Examine the file", "description": "Check it"})  [wrong]
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     Bash({"command": "Examine the file", "description": "Check it"})
  Replay, all 27 splits:    fails in 9/27
  Replay, all 27 splits:    fails in 1/27 · trigger: `<tool_call>
<function=Bash>
<parameter=command>
python3 -c "print(1)"
</parameter>
<parameter=command>
Examine the file
</parameter>
<parameter=description>
Check it
</parameter>
</function>
</tool_call>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-qwen3_coder-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20qwen3_coder%20tool%20parser%3A%20call%200%20%28%60Bash%60%29%20arguments%20repeat%20the%20key%28s%29%20%60command%60%20%28duplicate%20JSON%20members%3B%20strict%20clients%20reject%20them%29%20%28streaming%29
```

### vllm#48347: text and call in one step
expected: call lost (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser internlm · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser internlm, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the internlm parser causes it: the call to `get_weather` is lost (1 written, 0 returned).
  All splits: With streaming, when several tokens share a delta, the internlm parser gets it wrong: the call to `get_weather` is lost (1 written, 0 returned); call 0 (`get_weather`) comes back with empty arguments instead of `{}`, which clients can't parse as JSON (+1 more in the report).

  The model wrote:          get_weather({"city": "Tokyo"}), text "Sure, let me check."
  Your server streamed:     text "Sure, let me check."  [wrong]
  Replay, your 3 deltas:    text "Sure, let me check."  [wrong] (3 of them carried several tokens)
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     get_weather({"city": "Tokyo"}), text "Sure, let me check."
  Replay, all 27 splits:    fails in 1/27 · trigger: `.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}<|action_end|>`
  Replay, all 27 splits:    fails in 3/27 · trigger: ` {"city": "` + `Tokyo"}}`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-internlm-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20internlm%20tool%20parser%3A%20the%20call%20to%20%60get_weather%60%20is%20lost%20%281%20written%2C%200%20returned%29%20when%20several%20tokens%20share%20a%20stream%20delta
```

### vllm#48020: DeepSeek V3.1, call body and end token in one step
expected: call lost (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the deepseek_v31 parser causes it: the call to `get_weather` is lost (1 written, 0 returned).
  All splits: With streaming, when several tokens share a delta, the deepseek_v31 parser gets it wrong: the call to `get_weather` is lost (1 written, 0 returned); call 0 (`get_weather`) arguments are not valid JSON: '{"city": "Paris' (+2 more in the report).

  The model wrote:          get_weather({"city": "Paris"})
  Your server streamed:     nothing (no call, no text)  [wrong]
  Replay, your 5 deltas:    nothing (no call, no text)  [wrong] (2 of them carried several tokens)
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     get_weather({"city": "Paris"})
  Replay, all 27 splits:    fails in 1/27 · trigger: `<｜tool▁sep｜>{"city": "Paris"}<｜tool▁call▁end｜>`
  Replay, all 27 splits:    fails in 7/27 · trigger: `"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-deepseek_v31-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20deepseek_v31%20tool%20parser%3A%20the%20call%20to%20%60get_weather%60%20is%20lost%20%281%20written%2C%200%20returned%29%20when%20several%20tokens%20share%20a%20stream%20delta
```

### same DeepSeek V3.1 output, 1 token per step
expected: server correct this time; at risk when several tokens share a delta · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:
  With streaming, when several tokens share a delta, the deepseek_v31 parser gets it wrong: the call to `get_weather` is lost (1 written, 0 returned); call 0 (`get_weather`) arguments are not valid JSON: '{"city": "Paris' (+2 more in the report).

  The model wrote:          get_weather({"city": "Paris"})
  Your server streamed:     get_weather({"city": "Paris"})  [matches]
  Replay, your 14 deltas:   get_weather({"city": "Paris"})  [matches]
  Replay, no streaming:     get_weather({"city": "Paris"})
  Replay, all 27 splits:    fails in 1/27 · trigger: `<｜tool▁sep｜>{"city": "Paris"}<｜tool▁call▁end｜>`
  Replay, all 27 splits:    fails in 7/27 · trigger: `"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-deepseek_v31-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20deepseek_v31%20tool%20parser%3A%20the%20call%20to%20%60get_weather%60%20is%20lost%20%281%20written%2C%200%20returned%29%20when%20several%20tokens%20share%20a%20stream%20delta
```

### reasoning: qwen3 + hermes, thinking then a call, 3 tokens per step
expected: server correct this time; at risk: thinking cut when its end shares a delta with </think> · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.
  note: your server returned reasoning_content but no --reasoning-parser was given: assuming <think>...</think> reasoning (qwen3); pass --reasoning-parser NAME for an exact check

! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:
  With streaming, when several tokens share a delta, the hermes parser gets it wrong: reasoning_content is '', the model's thinking was 'The user wants the weather.'; reasoning_content is 'The user wants the weather', the model's thinking was 'The user wants the weather.' (+2 more in the report).

  The model wrote:          thinking "The user wants the weather.", get_weather({"city": "Paris"})
  Your server streamed:     thinking "The user wants the weather.", get_weather({"city": "Paris"})  [matches]
  Replay, your 13 deltas:   thinking "The user wants the weather.", get_weather({"city": "Paris"})  [matches] (13 of them carried several tokens)
  Replay, no streaming:     thinking "The user wants the weather.", get_weather({"city": "Paris"})
  Replay, all 27 splits:    fails in 1/27 · trigger: `The user wants the weather.</think>`
  Replay, all 27 splits:    fails in 14/27 · trigger: `.</think>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20hermes%20tool%20parser%3A%20reasoning_content%20is%20%27%27%2C%20the%20model%27s%20thinking%20was%20%27The%20user%20wants%20the%20weather.%27%20when%20several%20tokens%20share%20a%20stream%20delta
```

### reasoning: last thinking token and </think> in one step
expected: thinking cut (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.
  note: your server returned reasoning_content but no --reasoning-parser was given: assuming <think>...</think> reasoning (qwen3); pass --reasoning-parser NAME for an exact check

✗ Your server streamed a wrong result, and the qwen3 reasoning parser causes it: reasoning_content is 'The user wants the weather', the model's thinking was 'The user wants the weather.'.
  All splits: With streaming, when several tokens share a delta, the hermes parser gets it wrong: reasoning_content is '', the model's thinking was 'The user wants the weather.'; reasoning_content is 'The user wants the weather', the model's thinking was 'The user wants the weather.' (+2 more in the report).

  The model wrote:          thinking "The user wants the weather.", get_weather({"city": "Paris"})
  Your server streamed:     thinking "The user wants the weather", get_weather({"city": "Paris"})  [wrong]
  Replay, your 5 deltas:    thinking "The user wants the weather", get_weather({"city": "Paris"})  [wrong] (4 of them carried several tokens)
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     thinking "The user wants the weather.", get_weather({"city": "Paris"})
  Replay, all 27 splits:    fails in 1/27 · trigger: `The user wants the weather.</think>`
  Replay, all 27 splits:    fails in 14/27 · trigger: `.</think>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20hermes%20tool%20parser%3A%20reasoning_content%20is%20%27%27%2C%20the%20model%27s%20thinking%20was%20%27The%20user%20wants%20the%20weather.%27%20when%20several%20tokens%20share%20a%20stream%20delta
```

### vllm#58147: qwen3 + qwen3_coder, quoted markup inside the thinking
expected: call to a tool not in the request · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser qwen3_coder · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser qwen3_coder, the format this output is in. Pass --parser if your server uses another.
  note: your server returned reasoning_content but no --reasoning-parser was given: assuming <think>...</think> reasoning (qwen3); pass --reasoning-parser NAME for an exact check
  note: the output has </think> without <think>: assuming the chat template opens thinking in the prompt

✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_weather`.
  All splits: With streaming, at any delta size, the qwen3_coder parser gets it wrong: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_weather` (+4 more in the report).

  The model wrote:          thinking "The format is: <tool_call> <function=fun...", get_weather({"city": "Paris"})
  Your server streamed:     thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it. </think>"  [wrong]
  Replay, your 151 deltas:  thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it. </think>"  [wrong]
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     thinking "The format is: <tool_call> <function=fun...", get_weather({"city": "Paris"})
  Replay, all 27 splits:    fails in 26/27
  Replay, all 27 splits:    fails in 1/27 · trigger: `<tool_call>
<function=function_name>
<parameter=parameter_name>
value
</parameter>
</function>
</tool_call>
Now call it.
</think>

<tool_call>
<function=get_weather>
<parameter=city>
Paris
</parameter>
</function>
</tool_call>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-qwen3_coder-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20qwen3_coder%20tool%20parser%3A%20an%20extra%20call%20to%20%60function_name%60%20that%20the%20model%20did%20not%20write%20%281%20written%2C%202%20returned%29%20%28streaming%29
```

### new: DeepSeek V3.1 text end and call start in one step
expected: text cut (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the deepseek_v31 parser causes it: your text 'Let me check that for you.' is not returned as content (content: 'Let me check that').
  All splits: With streaming, when several tokens share a delta, the deepseek_v31 parser gets it wrong: the call to `get_weather` is lost (1 written, 0 returned); your text 'Let me check that for you.' is not returned as content (content: 'Let me check that for you') (+3 more in the report).

  The model wrote:          get_weather({"city": "Paris"}), text "Let me check that for you."
  Your server streamed:     get_weather({"city": "Paris"}), text "Let me check that"  [wrong]
  Replay, your 7 deltas:    get_weather({"city": "Paris"}), text "Let me check that"  [wrong] (4 of them carried several tokens)
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     get_weather({"city": "Paris"}), text "Let me check that for you."
  Replay, all 27 splits:    fails in 1/27 · trigger: `<｜tool▁sep｜>{"city": "Paris"}<｜tool▁call▁end｜>`
  Replay, all 27 splits:    fails in 6/27 · trigger: `.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-deepseek_v31-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20deepseek_v31%20tool%20parser%3A%20the%20call%20to%20%60get_weather%60%20is%20lost%20%281%20written%2C%200%20returned%29%20when%20several%20tokens%20share%20a%20stream%20delta
```

