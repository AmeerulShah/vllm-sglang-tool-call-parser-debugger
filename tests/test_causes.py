"""Named causes, each from a real Qwen-on-vLLM report (validation/slice/), and the pieces they rest on."""
import json

from mock_server import serve

from vllm_sglang_tool_call_parser_debugger.capture import held_texts, stop_hold
from vllm_sglang_tool_call_parser_debugger.diagnose import compare_expected

TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]


def _req(tmp_path, **kw):
    p = tmp_path / "req.json"
    p.write_text(json.dumps({"model": "mock-model", "messages": [{"role": "user", "content": "hi"}], "tools": TOOLS,
                             "stream": False, **kw}))
    return str(p)


def test_template_closed_thinking_reads_prompt_from_server(cli, tmp_path):
    # vllm#53284: the prompt ends with <think></think>, enable_thinking not sent: the answer comes back as reasoning.
    raw = "Sure, here is the plan."
    msg = {"role": "assistant", "content": None, "reasoning": raw}
    srv, url, _ = serve("vllm", raw, msg, version="0.34.0", prompt_tail="<think>\n\n</think>\n\n")
    try:
        r = cli("vllm", "--server", url, "--request", _req(tmp_path, chat_template_kwargs={"reasoning_effort": "none"}),
                "--parser", "qwen3_coder", "--reasoning-parser", "qwen3", "--out", str(tmp_path / "o"))
    finally:
        srv.shutdown()
    assert "already closed the thinking" in r.stdout and '"enable_thinking": false' in r.stdout, r.stdout + r.stderr


def test_reasoning_field_note(cli, tmp_path):
    # vllm#37558: vLLM 0.16+ sends `reasoning` only; clients reading `reasoning_content` show nothing.
    raw = "<think>\nCheck the weather.\n</think>\n\n<tool_call>\n{\"name\": \"get_weather\", \"arguments\": {\"city\": \"Paris\"}}\n</tool_call>"
    msg = {"role": "assistant", "content": None, "reasoning": "\nCheck the weather.\n", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'}}]}
    srv, url, _ = serve("vllm", raw, msg, version="0.34.0")
    try:
        r = cli("vllm", "--server", url, "--request", _req(tmp_path), "--parser", "hermes", "--reasoning-parser", "qwen3",
                "--out", str(tmp_path / "o"))
    finally:
        srv.shutdown()
    assert "`reasoning` field only" in r.stdout, r.stdout + r.stderr


def test_thinking_never_closed_is_the_model(cli, tmp_path):
    # vllm#55420: the model samples its end token inside <think>: empty content is the model, not the server.
    out = tmp_path / "raw.txt"
    out.write_text("Let me plan the refactor. First the module layout, then")
    r = cli("vllm", "--output", str(out), "--parser", "qwen3_coder", "--reasoning-parser", "qwen3", "--prompt-think",
            "--out", str(tmp_path / "o"))
    assert "ended inside its thinking" in r.stdout, r.stdout + r.stderr


def test_malformed_markup_is_the_generation(cli, tmp_path):
    # vllm#56077: ngram speculative decoding wrote <function=run_shell command="ls">.
    out = tmp_path / "raw.txt"
    out.write_text('<tool_call>\n<function=run_shell command="ls">\n</function>\n</tool_call>')
    r = cli("vllm", "--output", str(out), "--parser", "qwen3_coder", "--out", str(tmp_path / "o"))
    assert "output is malformed" in r.stdout and "generation" in r.stdout, r.stdout + r.stderr


def test_string_where_schema_says_array():
    # vllm#43238: qwen3_xml returned an array argument as a JSON string.
    tools = [{"type": "function", "function": {"name": "save", "parameters": {
        "type": "object", "properties": {"tasks": {"type": "array"}}}}}]
    exp = {"calls": [{"name": "save", "args": {"tasks": [{"done": True}]}}], "content": "", "quoted": 0}
    got = {"calls": [{"name": "save", "arguments": json.dumps({"tasks": '[{"done": true}]'})}], "content": None}
    assert any("schema says array" in d for d in compare_expected(exp, got, tools))
    got_ok = {"calls": [{"name": "save", "arguments": json.dumps({"tasks": [{"done": True}]})}], "content": None}
    assert not compare_expected(exp, got_ok, tools)


def test_stop_strings_hold_back_text():
    # vllm#38789: with stop strings vLLM holds back len(longest stop) - 1 characters of every delta.
    assert stop_hold({"stop": ["Observation:"]}) == 11 and stop_hold({}) == 0
    assert held_texts(["ab", "cd", "ef"], 2) == ["", "ab", "cdef"]
