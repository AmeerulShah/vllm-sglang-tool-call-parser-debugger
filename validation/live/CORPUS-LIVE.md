# The real-output corpus through vLLM's real server

Every vLLM entry in `validation/real/corpus.py` (29 issues), on each version it lists (43 server runs on 0.20.2, 0.27.1, 0.30.0 and 0.34.0). `realserver.py` serves the reported model output from a scripted engine, 3 tokens per step, with the reporter's tool and reasoning parsers; `toolcall-check --server` checks it without and with streaming. Each line compares what the server sent with toolcall-check's replay. Reproduce: `python validation/live/corpus_live.py`.
### vllm#17161 on 0.20.2 (llama3_json)
- non-streamed: replay = server. Server: `get_current_weather({"location": "Boston", "unit": "fahrenheit"})`. Replay: `get_current_weather({"location": "Boston", "unit": "fahrenheit"})`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser is not built for it: it picks up the call without streaming here, but that is not reliable.
- streamed: replay = server. Server: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Replay: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser is not built for it: it picks up the call without streaming here, but that is not reliable.

### vllm#17161 on 0.30.0 (llama3_json)
- non-streamed: replay = server. Server: `get_current_weather({"location": "Boston", "unit": "fahrenheit"})`. Replay: `get_current_weather({"location": "Boston", "unit": "fahrenheit"})`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser is not built for it: it picks up the call without streaming here, but that is not reliable.
- streamed: replay = server. Server: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Replay: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser is not built for it: it picks up the call without streaming here, but that is not reliable.

### vllm#17161 on 0.34.0 (llama3_json)
- non-streamed: replay = server. Server: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Replay: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser returns no tool call.
- streamed: replay = server. Server: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Replay: `text "<tool_call> {"name": "get_current_weather", "arguments": {"l..."`. Verdict: ✗ This output is in hermes's format, not llama3_json's: the model called `get_current_weather`, and the llama3_json parser returns no tool call.

### vllm#16190 on 0.34.0 (mistral_pre_v11)
- non-streamed: replay = server. Server: `text "[{"name": "get_weather", "arguments": {"location": "San Fran..."`. Replay: `text "[{"name": "get_weather", "arguments": {"location": "San Fran..."`. Verdict: ✗ The output holds a tool call without its start marker `[TOOL_CALLS]`, so the mistral parser returns it as text. The marker was stripped before parsing, or the model skipped it.
- streamed: replay = server. Server: `text "[{"name": "get_weather", "arguments": {"location": "San Fran..."`. Replay: `text "[{"name": "get_weather", "arguments": {"location": "San Fran..."`. Verdict: ✗ The output holds a tool call without its start marker `[TOOL_CALLS]`, so the mistral parser returns it as text. The marker was stripped before parsing, or the model skipped it.

### vllm#57699 on 0.30.0 (qwen3_coder)
- non-streamed: replay = server. Server: `ThinQ_Connect({})`. Replay: `ThinQ_Connect({})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`ThinQ_Connect`) is missing parameter(s) `body`. With streaming, at any delta size, the qwen3_coder parser gets it wrong too: call 0 (`ThinQ_Con
- streamed: replay = server. Server: `ThinQ_Connect({"body":)`. Replay: `ThinQ_Connect({"body":)`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`ThinQ_Connect`) arguments are not valid JSON: '{"body": '.

### vllm#57699 on 0.34.0 (qwen3_coder)
- non-streamed: replay = server. Server: `ThinQ_Connect({})`. Replay: `ThinQ_Connect({})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`ThinQ_Connect`) is missing parameter(s) `body`. With streaming, at any delta size, the qwen3_coder parser gets it wrong too: call 0 (`ThinQ_Con
- streamed: replay = server. Server: `ThinQ_Connect({"body":)`. Replay: `ThinQ_Connect({"body":)`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`ThinQ_Connect`) arguments are not valid JSON: '{"body": '.

### vllm#39771 on 0.20.2 (qwen3_coder)
- non-streamed: replay = server. Server: `text "<tool_call> <function=get_weather> <parameter=truncated_para..."`. Replay: `text "<tool_call> <function=get_weather> <parameter=truncated_para..."`. Verdict: ✗ The model called `get_weather`, but the qwen3_coder parser returns no tool call, only text. With streaming, at any delta size, the qwen3_coder parser gets it wrong too: call 0 (`get_weather`) arguments are {"truncated_
- streamed: replay = server. Server: `get_weather({"truncated_param_no_gt<parameter=city": "Dallas", "city": "Dallas"})`. Replay: `get_weather({"truncated_param_no_gt<parameter=city": "Dallas", "city": "Dallas"})`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`get_weather`) arguments are {"truncated_param_no_gt<parameter=city": "Dallas", "city": "Dallas"}, the model wrote {"city": "Dallas"}.

### vllm#59218 on 0.30.0 (qwen3_coder)
- non-streamed: replay = server. Server: `get_weather({"city": "Paris"})`. Replay: `get_weather({"city": "Paris"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'Done.' is not returned as content (content: ''). Streaming returns it correctly.
- streamed: replay = server. Server: `get_weather({"city": "Paris"}), text "Done."`. Replay: `get_weather({"city": "Paris"}), text "Done."`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'Done.' is not returned as content (content: ''). Streaming returns it correctly.

### vllm#59218 on 0.34.0 (qwen3_coder)
- non-streamed: replay = server. Server: `get_weather({"city": "Paris"})`. Replay: `get_weather({"city": "Paris"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'Done.' is not returned as content (content: ''). Streaming returns it correctly.
- streamed: replay = server. Server: `get_weather({"city": "Paris"}), text "Done."`. Replay: `get_weather({"city": "Paris"}), text "Done."`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'Done.' is not returned as content (content: ''). Streaming returns it correctly.

### vllm#48294 on 0.20.2 (llama3_json)
- non-streamed: replay = server. Server: `get_weather({"city": "Tokyo"})`. Replay: `get_weather({"city": "Tokyo"})`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `get_weather({"city": "Tokyo"})`. Replay: `get_weather({"city": "Tokyo"})`. Verdict: ! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:

### vllm#48294 on 0.30.0 (llama3_json)
- non-streamed: replay = server. Server: `get_weather({"city": "Tokyo"})`. Replay: `get_weather({"city": "Tokyo"})`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `get_weather({"city": "Tokyo"})`. Replay: `get_weather({"city": "Tokyo"})`. Verdict: ! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:

### vllm#43713 on 0.20.2 (qwen3_xml)
- non-streamed: replay = server. Server: `read({"path": "README.md"}}, "path": "AGENTS.md"})`. Replay: `read({"path": "README.md"}}, "path": "AGENTS.md"})`. Verdict: ✗ Without streaming, the qwen3_xml parser gets this output wrong: 2 tool call(s) written, 1 returned; call 0 (`read`) arguments are not valid JSON: '{"path": "README.md"}}, "path": "AGENTS.md"}'. With streaming, at any d
- streamed: replay = server. Server: `readread({"path": "README.md"}}, "path": "AGENTS.md"})`. Replay: `readread({"path": "README.md"}}, "path": "AGENTS.md"})`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_xml parser causes it: 2 tool call(s) written, 1 returned (lost: `read`, `read`) (not written by the model as a call: `readread`); call 0 is named `readread`, the model

### vllm#43713 on 0.30.0 (qwen3_xml)
- non-streamed: replay = server. Server: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Replay: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Verdict: ✓ The qwen3_xml parser handles this output correctly, with and without streaming, under all 27 delta splits.
- streamed: replay = server. Server: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Replay: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Verdict: ✓ The qwen3_xml parser handles this output correctly, with and without streaming, under all 27 delta splits.

### vllm#43713 on 0.34.0 (qwen3_xml)
- non-streamed: replay = server. Server: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Replay: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Verdict: ✓ The qwen3_xml parser handles this output correctly, with and without streaming, under all 27 delta splits.
- streamed: replay = server. Server: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Replay: `read({"path": "README.md"}), read({"path": "AGENTS.md"})`. Verdict: ✓ The qwen3_xml parser handles this output correctly, with and without streaming, under all 27 delta splits.

### vllm#44326 on 0.20.2 (glm47)
- non-streamed: replay = server. Server: `get_current_time({})`. Replay: `get_current_time({})`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `nothing (no call, no text)`. Replay: `nothing (no call, no text)`. Verdict: ✗ Your server broke the request's tool-call contract: `finish_reason` is "tool_calls" but no tool call came back, so clients take the tool branch and find nothing to run.

### vllm#45167 on 0.34.0 (hermes)
- non-streamed: replay = server. Server: `text "<tool_call> {"name": "edit_file", "arguments": {"content": "..."`. Replay: `text "<tool_call> {"name": "edit_file", "arguments": {"content": "..."`. Verdict: ✗ The model called `edit_file`, but the hermes parser returns no tool call, only text. With streaming, at any delta size, the hermes parser gets it wrong too: call 0 (`edit_file`) arguments are not valid JSON: '{"content
- streamed: replay = server. Server: `edit_file({"content": "예시 태그:)`. Replay: `edit_file({"content": "예시 태그:)`. Verdict: ✗ Your server streamed a wrong result, and the hermes parser causes it: call 0 (`edit_file`) arguments are not valid JSON: '{"content": "예시 태그:'.

### vllm#48931 on 0.20.2 (deepseek_v4)
- non-streamed: replay = server. Server: `text "<｜DSML｜invoke name="terminal"><｜DSML｜parameter name="command..."`. Replay: `text "<｜DSML｜invoke name="terminal"><｜DSML｜parameter name="command..."`. Verdict: ✗ The model called `terminal`, but the deepseek_v4 parser returns no tool call, only text. With streaming, at any delta size, the deepseek_v4 parser gets it wrong too: extra text returned as content: '<｜DSML｜invoke name=
- streamed: replay = server. Server: `terminal({"command": "echo hi"}), text "<｜DSML｜invoke name="terminal"><｜DSML｜parameter name="command..."`. Replay: `terminal({"command": "echo hi"}), text "<｜DSML｜invoke name="terminal"><｜DSML｜parameter name="command..."`. Verdict: ✗ Your server streamed a wrong result, and the deepseek_v4 parser causes it: extra text returned as content: '<｜DSML｜invoke name="terminal"><｜DSML｜parameter name="command" string="true">echo'.

### vllm#48931 on 0.30.0 (deepseek_v4)
- non-streamed: replay = server. Server: `terminal({"command": "echo hi"})`. Replay: `terminal({"command": "echo hi"})`. Verdict: ✓ The deepseek_v4 parser handles this output correctly, with and without streaming, under all 27 delta splits.
- streamed: replay = server. Server: `terminal({"command": "echo hi"})`. Replay: `terminal({"command": "echo hi"})`. Verdict: ✓ The deepseek_v4 parser handles this output correctly, with and without streaming, under all 27 delta splits.

### vllm#49248 on 0.34.0 (glm47)
- non-streamed: replay = server. Server: `search({})`. Replay: `search({})`. Verdict: ✗ Without streaming, the glm47 parser gets this output wrong: call 0 (`search`) is missing parameter(s) `query`; `search` is returned without its required parameter(s) `query`. Streaming gives the same wrong result.
- streamed: replay = server. Server: `search({})`. Replay: `search({})`. Verdict: ✗ Your server streamed a wrong result, and the glm47 parser causes it: call 0 (`search`) is missing parameter(s) `query`; `search` is returned without its required parameter(s) `query`.

### vllm#53431 on 0.27.1 (gemma4)
- non-streamed: replay = server. Server: `text "<|tool_call>:get_weather{location:<|"|>London<|"|>}<tool_cal..."`. Replay: `text "<|tool_call>:get_weather{location:<|"|>London<|"|>}<tool_cal..."`. Verdict: ✗ The output contains gemma4's markers (<|tool_call>, <tool_call|>, <|"|>) but the parser could not read the call inside them: the model wrote a malformed call, or the parser rejects it.
- streamed: replay = server. Server: `nothing (no call, no text)`. Replay: `nothing (no call, no text)`. Verdict: ✗ The output contains gemma4's markers (<|tool_call>, <tool_call|>, <|"|>) but the parser could not read the call inside them: the model wrote a malformed call, or the parser rejects it.

### vllm#53431 on 0.30.0 (gemma4)
- non-streamed: replay = server. Server: `get_weather({"location": "London"})`. Replay: `get_weather({"location": "London"})`. Verdict: ✓ The gemma4 parser handles this output correctly, with and without streaming, under all 27 delta splits.
- streamed: replay = server. Server: `get_weather({"location": "London"})`. Replay: `get_weather({"location": "London"})`. Verdict: ✓ The gemma4 parser handles this output correctly, with and without streaming, under all 27 delta splits.

### vllm#54256 on 0.34.0 (gemma4 + gemma4)
- non-streamed: replay = server. Server: `thinking "Let me inspect the code at the crash poi...", text "call:bash{command:<|"|>cat /work/src/entry.c<|"|>}"`. Replay: `thinking "Let me inspect the code at the crash poi...", text "call:bash{command:<|"|>cat /work/src/entry.c<|"|>}"`. Verdict: ✗ The output holds a tool call without its start marker `<|tool_call>`. The marker was stripped before parsing, or the model never wrote it.
- streamed: replay = server. Server: `thinking "Let me inspect the code at the crash poi...", text "call:bash{command:<|"|>cat /work/src/entry.c<|"|>}"`. Replay: `thinking "Let me inspect the code at the crash poi...", text "call:bash{command:<|"|>cat /work/src/entry.c<|"|>}"`. Verdict: ✗ The output holds a tool call without its start marker `<|tool_call>`. The marker was stripped before parsing, or the model never wrote it.

### vllm#56658 on 0.30.0 (qwen3_coder)
- non-streamed: replay = server. Server: `text "The literal marker is `"`. Replay: `text "The literal marker is `"`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'The literal marker is `<tool_call>` and prose continues.' is not returned as content (content: 'The literal marker is `'). Streaming gives th
- streamed: replay = server. Server: `text "The literal marker is `"`. Replay: `text "The literal marker is `"`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: your text 'The literal marker is `<tool_call>` and prose continues.' is not returned as content (content: 'The literal marker is `').

### vllm#56658 on 0.34.0 (qwen3_coder)
- non-streamed: replay = server. Server: `text "The literal marker is `"`. Replay: `text "The literal marker is `"`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: your text 'The literal marker is `<tool_call>` and prose continues.' is not returned as content (content: 'The literal marker is `'). Streaming gives th
- streamed: replay = server. Server: `text "The literal marker is `"`. Replay: `text "The literal marker is `"`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: your text 'The literal marker is `<tool_call>` and prose continues.' is not returned as content (content: 'The literal marker is `').

### vllm#57541 on 0.30.0 (qwen3_coder)
- non-streamed: replay = server. Server: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml"`. Replay: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml"`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: it turns tool-call markup that the model quoted (in a code fence or backticks) into a real tool call. Streaming gives the same wrong result.
- streamed: replay = server. Server: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml ``` That is the ..."`. Replay: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml ``` That is the ..."`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: it turns tool-call markup that the model quoted (in a code fence or backticks) into a real tool call.

### vllm#57541 on 0.34.0 (qwen3_coder)
- non-streamed: replay = server. Server: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml"`. Replay: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml"`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: it turns tool-call markup that the model quoted (in a code fence or backticks) into a real tool call. Streaming gives the same wrong result.
- streamed: replay = server. Server: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml ``` That is the ..."`. Replay: `Bash({"command": "ls -la"}), text "Here is what a tool call looks like: ```xml ``` That is the ..."`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: it turns tool-call markup that the model quoted (in a code fence or backticks) into a real tool call.

### vllm#58147 on 0.30.0 (qwen3_coder + qwen3)
- non-streamed: replay = server. Server: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"})`. Replay: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_weather` (+
- streamed: replay = server. Server: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it."`. Replay: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it."`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_we

### vllm#58147 on 0.34.0 (qwen3_coder + qwen3)
- non-streamed: replay = server. Server: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"})`. Replay: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_weather` (+
- streamed: replay = server. Server: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it."`. Replay: `thinking "The format is:", function_name({"parameter_name": "value"}), get_weather({"city": "Paris"}), text "Now call it."`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: an extra call to `function_name` that the model did not write (1 written, 2 returned); call 0 is named `function_name`, the model wrote `get_we

### vllm#58486 on 0.30.0 (minimax_m2 + minimax_m2_append_think)
- non-streamed: replay = server. Server: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Replay: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Verdict: ✗ Without streaming, the minimax_m2 parser gets this output wrong: your text '<think>I should add them.</think>' is not returned as content (content: '<think>I should add them.'). Streaming gives the same wrong result.
- streamed: replay = server. Server: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Replay: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Verdict: ✗ Your server streamed a wrong result, and the minimax_m2 parser causes it: your text '<think>I should add them.</think>' is not returned as content (content: '<think>I should add them.').

### vllm#58486 on 0.34.0 (minimax_m2 + minimax_m2_append_think)
- non-streamed: replay = server. Server: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Replay: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Verdict: ✗ Without streaming, the minimax_m2 parser gets this output wrong: your text '<think>I should add them.</think>' is not returned as content (content: '<think>I should add them.'). Streaming gives the same wrong result.
- streamed: replay = server. Server: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Replay: `add({"a": 3, "b": 5}), text "<think>I should add them."`. Verdict: ✗ Your server streamed a wrong result, and the minimax_m2 parser causes it: your text '<think>I should add them.</think>' is not returned as content (content: '<think>I should add them.').

### vllm#58824 on 0.34.0 (llama3_json)
- non-streamed: replay = server. Server: `text "{"a": 1} is a dict"`. Replay: `text "{"a": 1} is a dict"`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `text "is a dict"`. Replay: `text "is a dict"`. Verdict: ✗ Your server streamed a wrong result, and the llama3_json parser causes it: your text '{"a": 1} is a dict' is not returned as content (content: 'is a dict').

### vllm#60342 on 0.30.0 (deepseek_v3)
- non-streamed: replay = server. Server: `nothing (no call, no text)`. Replay: `nothing (no call, no text)`. Verdict: ✗ The model called `get_weather`, but the deepseek_v3 parser returns no tool call, and the client receives an empty message. With streaming, at any delta size, the deepseek_v3 parser gets it wrong too: call 0 (`get_weath
- streamed: replay = server. Server: `get_weather({)`. Replay: `get_weather({)`. Verdict: ✗ Your server streamed a wrong result, and the deepseek_v3 parser causes it: call 0 (`get_weather`) arguments are not valid JSON: '{'.

### vllm#63309 on 0.34.0 (hermes)
- non-streamed: replay = server. Server: `text "The literal <tool_call> tag opens a call. Done."`. Replay: `text "The literal <tool_call> tag opens a call. Done."`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `text "The literal"`. Replay: `text "The literal"`. Verdict: ✗ Your server streamed a wrong result, and the hermes parser causes it: your text 'The literal <tool_call> tag opens a call. Done.' is not returned as content (content: 'The literal').

### vllm#63358 on 0.34.0 (hermes)
- non-streamed: replay = server. Server: `text "First. <tool_call> {"name": "get_weather", "arguments": {"ci..."`. Replay: `text "First. <tool_call> {"name": "get_weather", "arguments": {"ci..."`. Verdict: ✗ The model called `get_weather`, but the hermes parser returns no tool call, only text. With streaming, at any delta size, the hermes parser gets it wrong too: your text 'First. Second. <tool_call>' is not returned as c
- streamed: replay = server. Server: `get_weather({"city": "Paris"}), text "First."`. Replay: `get_weather({"city": "Paris"}), text "First."`. Verdict: ✗ Your server streamed a wrong result, and the hermes parser causes it: your text 'First. Second. <tool_call>' is not returned as content (content: 'First.').

### vllm#65242 on 0.34.0 (hermes)
- non-streamed: replay = server. Server: `f({"a": 1})`. Replay: `f({"a": 1})`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `f({"a": 1}, "name": "f")`. Replay: `f({"a": 1}, "name": "f")`. Verdict: ✗ Your server streamed a wrong result, and the hermes parser causes it: call 0 (`f`) arguments are not valid JSON: '{"a": 1}, "name": "f"'.

### vllm#65774 on 0.34.0 (qwen3_coder)
- non-streamed: replay = server. Server: `Bash({"command": "Examine the file", "description": "Check it"})`. Replay: `Bash({"command": "Examine the file", "description": "Check it"})`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `Bash({"command": "python3 -c \"print(1)\")`. Replay: `Bash({"command": "python3 -c \"print(1)\")`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_coder parser causes it: call 0 (`Bash`) arguments are not valid JSON: '{"command": "python3 -c \\"print(1)\\"'.

### vllm#67157 on 0.34.0 (qwen3_xml)
- non-streamed: replay = server. Server: `nothing (no call, no text)`. Replay: `nothing (no call, no text)`. Verdict: ✗ This output is in hermes's format, not qwen3_xml's: the model called `get_weather`, and the qwen3_xml parser returns no tool call.
- streamed: replay = server. Server: `nothing (no call, no text)`. Replay: `nothing (no call, no text)`. Verdict: ✗ This output is in hermes's format, not qwen3_xml's: the model called `get_weather`, and the qwen3_xml parser returns no tool call.

### vllm#67471 on 0.34.0 (glm47)
- non-streamed: replay = server. Server: `rag_search({})`. Replay: `rag_search({})`. Verdict: ✗ Without streaming, the glm47 parser gets this output wrong: `rag_search` is returned without its required parameter(s) `query`. Streaming gives the same wrong result.
- streamed: replay = server. Server: `rag_search({})`. Replay: `rag_search({})`. Verdict: ✗ Your server streamed a wrong result, and the glm47 parser causes it: `rag_search` is returned without its required parameter(s) `query`.

### vllm#69190 on 0.34.0 (qwen3_xml + qwen3)
- non-streamed: replay = server. Server: `thinking "I should call get_weather."`. Replay: `thinking "I should call get_weather."`. Verdict: ✗ The model called `get_weather`, but the qwen3_xml parser returns no tool call, and the client receives an empty message. A stray special token `<|im_start|>` sits inside the call. Streaming gives the same wrong result.
- streamed: replay = server. Server: `thinking "I should call get_weather."`. Replay: `thinking "I should call get_weather."`. Verdict: ✗ Your server streamed a wrong result, and the qwen3_xml parser causes it: the call to `get_weather` is lost (1 written, 0 returned).

### vllm#48347 on 0.34.0 (internlm)
- non-streamed: replay = server. Server: `get_weather({"city": "Tokyo"}), text "Sure, let me check."`. Replay: `get_weather({"city": "Tokyo"}), text "Sure, let me check."`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `get_weather({"city": "Tokyo"}), text "Sure, let me check."`. Replay: `get_weather({"city": "Tokyo"}), text "Sure, let me check."`. Verdict: ! Your server streamed this response correctly: its deltas did not trigger a parser bug. But the same output breaks under other delta splits:

### vllm#60341 on 0.34.0 (internlm)
- non-streamed: replay = server. Server: `text "Let me compute that. <|action_start|><|interpreter|>print(1)..."`. Replay: `text "Let me compute that. <|action_start|><|interpreter|>print(1)..."`. Verdict: ! Your server returned this response correctly (no streaming). If you stream these requests, the same output breaks:
- streamed: replay = server. Server: `text "Let me compute that."`. Replay: `text "Let me compute that."`. Verdict: ✗ Your server streamed a wrong result, and the internlm parser causes it: your text 'Let me compute that. <|action_start|><|interpreter|>print(1)<|action_end|>' is not returned as content (content: 'Let me compute that.'

### vllm#61206 on 0.30.0 (qwen3_coder + qwen3)
- non-streamed: replay = server. Server: `thinking "Reason.", echo_payload({"text": "alpha <think>literal omega"})`. Replay: `thinking "Reason.", echo_payload({"text": "alpha <think>literal omega"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`echo_payload`) arguments are {"text": "alpha <think>literal omega"}, the model wrote {"text": "alpha <think>literal</think> omega"}. With strea
- streamed: replay = server. Server: `thinking "Reason.", echo_payload({"text": "alpha <think>literal</think> omega"})`. Replay: `thinking "Reason.", echo_payload({"text": "alpha <think>literal</think> omega"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`echo_payload`) arguments are {"text": "alpha <think>literal omega"}, the model wrote {"text": "alpha <think>literal</think> omega"}. With strea

### vllm#61206 on 0.34.0 (qwen3_coder + qwen3)
- non-streamed: replay = server. Server: `thinking "Reason.", echo_payload({"text": "alpha <think>literal omega"})`. Replay: `thinking "Reason.", echo_payload({"text": "alpha <think>literal omega"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`echo_payload`) arguments are {"text": "alpha <think>literal omega"}, the model wrote {"text": "alpha <think>literal</think> omega"}. With strea
- streamed: replay = server. Server: `thinking "Reason.", echo_payload({"text": "alpha <think>literal</think> omega"})`. Replay: `thinking "Reason.", echo_payload({"text": "alpha <think>literal</think> omega"})`. Verdict: ✗ Without streaming, the qwen3_coder parser gets this output wrong: call 0 (`echo_payload`) arguments are {"text": "alpha <think>literal omega"}, the model wrote {"text": "alpha <think>literal</think> omega"}. With strea

**Replay equals the real server in 86 of 86 runs.**
