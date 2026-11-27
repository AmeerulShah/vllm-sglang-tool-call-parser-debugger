"""A fresh, blind sample: 30 tool-call issues drawn at random (seed 2026) from the 384 vLLM and SGLang issues not
used before (not in the 40-report sample, not in validation/real). Each in-scope issue becomes a case built from the
output it quotes ("quoted") or, where it describes the output exactly but doesn't paste it, rebuilt in the model's
format ("rebuilt"). The full classification of all 30 is in SCORE.md.
"""
W = {"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}


def tool(name, *params, required=()):
    return {"type": "function", "function": {"name": name, "parameters": {
        "type": "object", "properties": {p: {"type": "string"} for p in params}, "required": list(required)}}}


GLM_CALL = ("<tool_call>bash\n<arg_key>command</arg_key>\n<arg_value>find /testbed -type f -name \"*.py\" | grep -E "
            "\"(runserver|management)\" | head -20</arg_value>\n</tool_call>")
READS = ["D:\\\\Source\\\\cdm\\\\README.md", "D:\\\\Source\\\\cdm\\\\AGENTS.md", "D:\\\\Source\\\\cdm\\\\openspec\\\\project.md"]

CASES = [
    dict(issue="sglang#14433", engine="sglang", versions=["0.5.9", "0.5.23"], parser="glm45", reasoning_parser="glm45",
         source="quoted", problem="tool call written inside the thinking: message empty, tool_calls []",
         output="<think>Let me first explore the repository structure.\n" + GLM_CALL, tools=[tool("bash", "command")]),
    dict(issue="sglang#16371", engine="sglang", versions=["0.5.9", "0.5.23"], parser="glm47", source="rebuilt",
         problem="several calls streamed: arguments of all calls concatenated into one",
         output="".join(f"<tool_call>Read<arg_key>file_path</arg_key><arg_value>{p}</arg_value></tool_call>" for p in READS),
         tools=[tool("Read", "file_path")]),
    dict(issue="sglang#23071", engine="sglang", versions=["0.5.9", "0.5.17"], parser="minimax_m2", source="rebuilt",
         problem="streamed call split in two entries: name null, arguments duplicated",
         output='<minimax:tool_call>\n<invoke name="bash">\n<parameter name="command">cd /repo && pytest -x 2>&1 | head -100'
                '</parameter>\n<parameter name="description">Run tests</parameter>\n</invoke>\n</minimax:tool_call>',
         tools=[tool("bash", "command", "description")]),
    dict(issue="sglang#31912", engine="sglang", versions=["0.5.17", "0.5.23"], parser="pythonic", source="quoted",
         problem="truncated pythonic call pins the CPU (regex backtracking)",
         output="[search(" + ", ".join(f"a{i}=1" for i in range(22)),
         tools=[tool("search")]),
    dict(issue="vllm#21301", engine="vllm", versions=["0.20.2"], parser="hermes", reasoning_parser="deepseek_r1",
         source="rebuilt", problem="streamed zero-argument call has no arguments field",
         output='<think>\nThe user asks the time; call current_time.\n</think>\n\n<tool_call>\n{"name": "current_time", '
                '"arguments": {}}\n</tool_call>', tools=[tool("current_time", "timezone_name")]),
    dict(issue="vllm#35221", engine="vllm", versions=["0.20.2", "0.30.0", "0.34.0"], parser="hermes",
         reasoning_parser="qwen3", prompt_think=True, source="quoted",
         problem="output cut off inside the thinking is returned as content", output="Thinking Process:\n\n1"),
    dict(issue="vllm#36654", engine="vllm", versions=["0.20.2", "0.34.0"], parser="deepseek_v32",
         reasoning_parser="deepseek_v3", prompt_think=True, source="rebuilt",
         problem="DSML tool call left inside reasoning: content None, tool_calls []",
         output='I need to search for this.\n\n<｜DSML｜function_calls>\n<｜DSML｜invoke name="google_search-google_search">\n'
                '<｜DSML｜parameter name="query" string="true">specific event in 1962 printer strike</｜DSML｜parameter>\n'
                '</｜DSML｜invoke>\n</｜DSML｜function_calls>',
         tools=[tool("google_search-google_search", "query")],
         chat_template_kwargs={"thinking": True}),
    dict(issue="vllm#43220", engine="vllm", versions=["0.20.2", "0.34.0"], parser="qwen3_coder", reasoning_parser="qwen3",
         source="rebuilt", problem="thinking cut when its end shares a delta with </think><tool_call> (MTP)",
         output="<think> I will use the tool Write.</think><tool_call>\n<function=Write>\n<parameter=path>\nnotes.txt\n"
                "</parameter>\n</function>\n</tool_call>", tools=[tool("Write", "path")]),
    dict(issue="vllm#55495", engine="vllm", versions=["0.27.1", "0.30.0"], parser="qwen3_xml", source="rebuilt",
         problem="arguments cut, raw </parameter leaks, for a value with newlines and $",
         output="<tool_call>\n<function=exec_command>\n<parameter=cmd>\ntimeout 7\necho SAC_NAME=$SAC_NAME; echo "
                "CCA=$SCITEX_CARDS_AGENT_ID\n</parameter>\n</function>\n</tool_call>",
         tools=[tool("exec_command", "cmd")]),
    dict(issue="vllm#65934", engine="vllm", versions=["0.27.1", "0.30.0", "0.34.0"], parser="olmo3", source="quoted",
         problem="plain text starting with < (e.g. <p>hello) disappears while streaming", output="<p>hello",
         tools=[tool("dummy")]),
]
