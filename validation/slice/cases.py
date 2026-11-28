"""The slice: Qwen-format tool calling on vLLM. Every in-scope 2026 issue becomes a case run through vLLM's real server
(`validation/live/realserver.py`, scripted model) on the reporter's version or the nearest one this repo supports, then
`toolcall-check --server` as the reporter would run it. `expect`: regexes the tool's output must all match (the verdict
names the reported problem and its cause). Triage of all 61 issues: TRIAGE.md.

Case fields: issue, versions, parser, reasoning_parser, output (the model's raw output), steps (tokens per engine
step: an int or a list), chunks (text per engine step, instead of output/steps), stream, request (extra request fields),
tools, prompt_tail (how the chat template ends the prompt), finish ("stop" or "length"), source ("quoted" from the issue,
"rebuilt" from its exact description), problem (what the reporter saw).
"""


def tool(name, *params, types=None, required=()):
    types = types or {}
    return {"type": "function", "function": {"name": name, "parameters": {
        "type": "object", "properties": {p: {"type": types.get(p, "string")} for p in params},
        "required": list(required)}}}


def hermes(name, args, before=""):
    import json
    return before + "<tool_call>\n" + json.dumps({"name": name, "arguments": args}, ensure_ascii=False) + "\n</tool_call>"


def xml(name, **params):
    body = "".join(f"<parameter={k}>\n{v}\n</parameter>\n" for k, v in params.items())
    return f"<tool_call>\n<function={name}>\n{body}</function>\n</tool_call>"


W = tool("get_weather", "city", required=["city"])
THINK_OPEN = "<think>\n"                      # Qwen3.5+ templates open the thinking in the prompt
THINK_CLOSED = "<think>\n\n</think>\n\n"      # thinking switched off by the template

CASES = [
    dict(issue="vllm#31871", versions=["0.13.0", "0.15.1", "0.17.0"], parser="hermes", source="quoted", stream=True,
         problem="streaming returns the raw <tool_call> text instead of tool_calls (non-streaming is right)",
         chunks=["<tool_call>", "\n", '{"name": "get_weather', '", "arguments": {"city": "Beijing"}}\n</tool_call>'],
         tools=[W], expect=[r"streamed a wrong result", r"get_weather"]),
    dict(issue="vllm#32152", versions=["0.16.0", "0.19.0"], parser="hermes", source="rebuilt", stream=True,
         problem="final } of the arguments dropped while streaming when tokens are chunked (MTP)",
         chunks=["<tool_call>", "\n", '{"name": "search", "arguments": ', '{"query": "weather in Seoul", "limit": 3',
                 '}}\n</tool_call>'],
         tools=[tool("search", "query", "limit", types={"limit": "integer"})],
         expect=[r"streamed a wrong result", r"not valid JSON|lost"], fixed=["0.19.0"]),
    dict(issue="vllm#32638", versions=["0.13.0", "0.16.0", "0.19.0"], parser="hermes", source="rebuilt", stream=True,
         problem="two calls in one message: their arguments come back broken, so the next request fails (Extra data)",
         chunks=["<tool_call>", "\n", '{"name": "write_todos", "arguments": {"todos": ["research", "write',
                 '"]}}\n</tool_call>', "\n" + hermes("write_file", {"path": "notes.md", "content": "# Notes"})],
         tools=[tool("write_todos", "todos", types={"todos": "array"}), tool("write_file", "path", "content")],
         expect=[r"streamed a wrong result", r"not valid JSON|lost"], fixed=["0.19.0"]),
    dict(issue="vllm#35266", versions=["0.15.1", "0.16.0"], parser="qwen3_coder", source="quoted", stream=True,
         problem="streamed arguments miss their opening {: JSON parse error on every call",
         chunks=["<tool_call>", "\n", "<function=bash>", "\n<parameter=command>",
                 '\nexport NVM_DIR="$HOME/.nvm" && nvm install 22\n', "</parameter>", "\n<parameter=description>",
                 "\nInstall Node.js 22 via nvm\n", "</parameter>", "\n", "</function>", "\n", "</tool_call>"],
         tools=[tool("bash", "command", "description")], expect=[r"streamed a wrong result", r"not valid JSON"]),
    dict(issue="vllm#35800", versions=["0.16.0", "0.20.2"], parser="qwen3_xml", reasoning_parser="qwen3", source="rebuilt",
         stream=True, steps=6, prompt_tail=THINK_OPEN,
         problem="with MTP (5 speculative tokens) streamed calls arrive with name null and arguments {}",
         output="The user wants the weather in Paris.\n</think>\n\n" + xml("get_weather", city="Paris"),
         tools=[W], expect=[r"stream", r"get_weather"]),
    dict(issue="vllm#36233", versions=["0.16.0"], parser="hermes", source="quoted", stream=False,
         request={"tool_choice": "required", "messages": [
             {"role": "user", "content": "Find flights from New York to Paris, then check the weather in Paris."},
             {"role": "tool", "name": "search_flights", "content": "Found 5 flights."},
             {"role": "tool", "name": "get_weather", "content": "72°F, partly cloudy."}]},
         problem="after both tools returned, vLLM still answers with tool calls (Ollama answers in text)",
         output='[{"name": "search_flights", "parameters": {"from_city": "New York", "to_city": "Paris"}}, '
                '{"name": "get_weather", "parameters": {"city": "Paris"}}]',  # vLLM 0.16 forces a JSON list for required
         tools=[tool("search_flights", "from_city", "to_city"), W], expect=[r"required", r"auto"], kind="note"),
    dict(issue="vllm#37558", versions=["0.17.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="rebuilt",
         stream=False, prompt_tail=THINK_OPEN,
         problem="Spring AI shows an empty reasoningContent although the model thinks",
         output="I should load the skill first.\n</think>\n\n" + xml("read_skill", skill_name="text-fee-agent"),
         tools=[tool("read_skill", "skill_name")], expect=[r"reasoning_content"], kind="note"),
    dict(issue="vllm#38106", versions=["0.18.1", "0.19.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_OPEN, request={"tool_choice": "required"},
         problem="tool_choice required + MTP: the model writes XML instead of JSON, the response has no calls but "
                 "finish_reason tool_calls",
         output="I need the weather.\n</think>\n\n" + xml("get_weather", city="Paris"),
         tools=[W], expect=[r"required", r"no (tool )?call|returned no|without a call|0 returned"]),
    dict(issue="vllm#38789", versions=["0.18.1"], parser="hermes", reasoning_parser="qwen3", source="quoted", stream=True,
         steps=1, request={"stop": ["Observation:"]},
         problem="streaming with stop strings leaks </think> into the content (non-streaming is right)",
         output="<think>\nThe user says hello. I will greet back.\n</think>\n\nHello! How can I help you today?",
         tools=[W], expect=[r"stop"]),
    dict(issue="vllm#43221", versions=["0.19.0", "0.20.2"], parser="qwen3_coder", reasoning_parser="qwen3",
         source="quoted", stream=True, steps=4, prompt_tail=THINK_OPEN,
         problem="the end of the thinking is cut when </think> and <tool_call> share a delta (MTP)",
         output="The user wants the weather in Paris, so I will call the tool now.\n</think>\n\n" + xml("get_weather", city="Paris"),
         tools=[W], expect=[r"stream", r"reasoning_content"]),
    dict(issue="vllm#43238", versions=["0.19.0"], parser="qwen3_xml", source="quoted", stream=False,
         problem="an array argument holding true/null comes back as a string instead of an array",
         output=xml("save_tasks", tasks='[{"title": "a", "done": true, "note": null}]'),
         tools=[tool("save_tasks", "tasks", types={"tasks": "array"})], expect=[r"tasks", r"array", r"string"]),
    dict(issue="vllm#47137", versions=["0.27.1", "0.30.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=True, steps=1, finish="length", prompt_tail=THINK_CLOSED,
         request={"chat_template_kwargs": {"enable_thinking": False}, "max_tokens": 4},
         problem="output cut by max_tokens inside <tool_call>: streaming drops the text, non-streaming returns it",
         output="<tool_call>\n<function", tools=[W], expect=[r"max_tokens", r"inside a tool call"]),
    dict(issue="vllm#53284", versions=["0.27.1", "0.30.0", "0.34.0"], parser="qwen3_coder", reasoning_parser="qwen3",
         source="quoted", stream=False, prompt_tail=THINK_CLOSED, request={"chat_template_kwargs": {"reasoning_effort": "none"}},
         problem="the template closes the thinking without enable_thinking=false: the whole answer comes back as reasoning",
         output="Sure, here is the plan: first collect the data, then summarise it.", tools=[W],
         expect=[r"enable_thinking"]),
    dict(issue="vllm#55420", versions=["0.27.1"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_OPEN,
         problem="the model samples <|im_end|> inside <think>: empty content, finish_reason stop",
         output="Let me plan the refactor. First I need to look at the module layout, then", tools=[W],
         expect=[r"ended inside its thinking"]),
    dict(issue="vllm#55552", versions=["0.27.1", "0.30.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=True, steps=3, prompt_tail=THINK_CLOSED,
         request={"tool_choice": "required", "chat_template_kwargs": {"enable_thinking": False}},
         problem="tool_choice required not enforced when streaming: plain text, finish_reason stop",
         output="7 × 8 = **56**", tools=[tool("calculator", "expression")], expect=[r"required"]),
    dict(issue="vllm#56077", versions=["0.27.1"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_OPEN,
         problem="ngram speculative decoding: calls come back with mangled names/arguments ({\"command=ls\": \"\"})",
         output='I will list the files with ls.\n</think>\n\n<tool_call>\n<function=run_shell command="ls">\n</function>\n</tool_call>',
         tools=[tool("run_shell", "command", required=["command"])], expect=[r"malformed", r"generation"]),
    dict(issue="vllm#34406", versions=["0.16.0"], parser="hermes", source="quoted", stream=False,
         problem="the arguments hold parameters the tool description says not to send with command=create",
         output=hermes("planning", {"step_status": "not_started", "step_notes": "", "step_index": 0, "title": "Gold price trend",
                                    "steps": ["Collect data", "Analyse trend"], "command": "create"}),
         tools=[tool("planning", "command", "title", "steps", "step_index", "step_status", "step_notes",
                     types={"steps": "array", "step_index": "integer"}, required=["command"])],
         expect=[r"returned this response correctly|handles this output correctly|came back as the model wrote"]),
    dict(issue="vllm#35221", versions=["0.16.0", "0.20.2", "0.30.0"], parser="hermes", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_OPEN, finish="length",
         problem="output cut off inside the thinking is returned as content",
         output="Thinking Process:\n\n1", tools=[W], expect=[r"max_tokens", r"inside the thinking"]),
    dict(issue="vllm#43220", versions=["0.20.2", "0.34.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="rebuilt",
         stream=True,
         problem="thinking cut when its end shares a delta with </think><tool_call> (MTP)",
         chunks=["<think>", " I will use the tool Write", ".</think>", "<tool_call>", "\n<function=Write>",
                 "\n<parameter=path>", "\nnotes.txt\n", "</parameter>", "\n</function>", "\n</tool_call>"],
         tools=[tool("Write", "path")], expect=[r"streamed a wrong result", r"reasoning_content"], fixed=["0.34.0"]),
    dict(issue="vllm#54808", versions=["0.27.1", "0.30.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_CLOSED,
         request={"tool_choice": "required", "chat_template_kwargs": {"enable_thinking": False}},
         problem="qwen3_coder ignores tool_choice required: the model answers in text",
         output="Hello! How can I help you today?", tools=[W, tool("get_time", "city")], expect=[r"required"]),
    dict(issue="vllm#54808b", versions=["0.27.1", "0.30.0"], parser="qwen3_coder", reasoning_parser="qwen3", source="quoted",
         stream=False, prompt_tail=THINK_CLOSED,
         request={"tool_choice": {"type": "function", "function": {"name": "get_time"}},
                  "chat_template_kwargs": {"enable_thinking": False}},
         problem="qwen3_coder ignores a named tool_choice: the model calls another tool",
         output=xml("get_weather", city="Paris"), tools=[W, tool("get_time", "city")], expect=[r"get_time"]),
    dict(issue="vllm#60769", versions=["0.30.0", "0.34.0"], parser="hermes", source="quoted", stream=False,
         prompt_tail=THINK_CLOSED, request={"tool_choice": "required", "chat_template_kwargs": {"enable_thinking": False}},
         problem="tool_choice required with the hermes structural tag allows one call: 1 call instead of 2",
         output=hermes("get_weather", {"city": "Paris"}), tools=[W], expect=[r"required", r"second call"], kind="note"),
    dict(issue="vllm#63346", versions=["0.30.0", "0.34.0"], parser="hermes", source="quoted", stream=False,
         request={"tool_choice": None},
         problem="tool_choice null: non-streaming drops the tool calls, streaming keeps them",
         output=hermes("get_weather", {"city": "Paris"}), tools=[W], expect=[r"tool_choice", r"null|auto"]),
    dict(issue="vllm#34322", versions=["0.15.1", "0.16.0"], parser="qwen3_coder", source="rebuilt", stream=True,
         problem="streaming crashes with IndexError in serving's end-of-stream flush (streamed_args_for_tool[index])",
         chunks=["<tool_call>", "\n<function=bash>\n<parameter=command>\nls -la\n", "</parameter>\n</function>\n</tool_call>"],
         tools=[tool("bash", "command")], expect=[r"stream broke", r"IndexError"]),
    dict(issue="vllm#36769", versions=["0.17.0"], parser="qwen3_coder", source="rebuilt", stream=False, finish="length",
         request={"max_tokens": 12},
         problem="'Error in extracting tool call from response': ValueError at function_call_str.index('>') (line 246), "
                 "so the function string has no '>': the output stops inside <function=...",
         output="<tool_call>\n<function=classify", tools=[tool("classify", "label")],
         expect=[r"max_tokens", r"inside a tool call"]),
    dict(issue="vllm#36769b", versions=["0.17.0"], parser="qwen3_coder", source="rebuilt", stream=False,
         problem="the same ValueError when the model itself drops the '>' (not cut off)",
         output="<tool_call>\n<function=classify\n</tool_call>", tools=[tool("classify", "label")],
         expect=[r"malformed", r"generation"]),
]
