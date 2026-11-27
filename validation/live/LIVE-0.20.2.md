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
```

### vllm#63309: stray <tool_call> in prose, streamed
expected: streamed text cut · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser hermes · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser hermes, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the hermes parser causes it: your text 'The literal <tool_call> tag opens a call. Done.' is not returned as content (content: 'The literal').

  The model wrote:          text "The literal <tool_call> tag opens a call. Done."
  Your server streamed:     text "The literal"  [wrong]
  Replay, your 30 deltas:   text "The literal"  [wrong]
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     text "The literal <tool_call> tag opens a call. Done."
  Replay, all 27 splits:    fails in 27/27

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): <work>/out/vllm-0.20.2-hermes-output.md
```

### vllm#65774: repeated parameter, streamed
expected: streamed arguments invalid · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser qwen3_coder · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser qwen3_coder, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`Bash`) arguments repeat the key(s) `command` (duplicate JSON members; strict clients reject them).
  All splits: With streaming, at any delta size, it gets it wrong: call 0 (`Bash`) arguments repeat the key(s) `command` (duplicate JSON members; strict clients reject them); 1 tool call(s) in your output, 0 returned (missing: `Bash`) (+1 more in the report).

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
```

### vllm#48347: text and call in one step
expected: call lost (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser internlm · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser internlm, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the internlm parser causes it: 1 tool call(s) in your output, 0 returned (missing: `get_weather`).
  All splits: With streaming when several tokens share a delta, it gets it wrong: 1 tool call(s) in your output, 0 returned (missing: `get_weather`); call 0 (`get_weather`) is missing parameter(s) `city` (+1 more in the report).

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
```

### vllm#48020: DeepSeek V3.1, call body and end token in one step
expected: call lost (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the deepseek_v31 parser causes it: 1 tool call(s) in your output, 0 returned (missing: `get_weather`).
  All splits: With streaming when several tokens share a delta, it gets it wrong: 1 tool call(s) in your output, 0 returned (missing: `get_weather`); call 0 (`get_weather`) arguments are not valid JSON: '{"city": "Paris' (+2 more in the report).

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
```

### same DeepSeek V3.1 output, 1 token per step
expected: server correct this time; at risk when several tokens share a delta · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:
  With streaming when several tokens share a delta, it gets it wrong: 1 tool call(s) in your output, 0 returned (missing: `get_weather`); call 0 (`get_weather`) arguments are not valid JSON: '{"city": "Paris' (+2 more in the report).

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
```

### new: DeepSeek V3.1 text end and call start in one step
expected: text cut (multi-token step) · exit 1

```text
toolcall-check · vllm 0.20.2 · --tool-call-parser deepseek_v31 · server vllm 0.20.2

  note: parser not given: checking --tool-call-parser deepseek_v31, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the deepseek_v31 parser causes it: your text 'Let me check that for you.' is not returned as content (content: 'Let me check that').
  All splits: With streaming when several tokens share a delta, it gets it wrong: 1 tool call(s) in your output, 0 returned (missing: `get_weather`); your text 'Let me check that for you.' is not returned as content (content: 'Let me check that for you') (+3 more in the report).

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
```

