"""--server end to end against a stand-in server that answers like the buggy engine did."""
import json

from mock_server import serve

TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
REQUEST = {"model": "mock-model", "messages": [{"role": "user", "content": "Weather in Paris?"}],
           "tools": TOOLS, "stream": False}


def _req(tmp_path):
    p = tmp_path / "req.json"
    p.write_text(json.dumps(REQUEST))
    return str(p)


def test_vllm_server_drops_text_after_call(cli, tmp_path):
    # vllm#59218: Qwen3-Coder XML; the text after the call never reaches the client without streaming.
    raw = "<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</parameter>\n</function>\n</tool_call>\nDone."
    msg = {"role": "assistant", "content": None, "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'}}]}
    srv, url, seen = serve("vllm", raw, msg, version="0.34.0")
    try:
        r = cli("vllm", "--server", url, "--request", _req(tmp_path), "--parser", "qwen3_coder",
                "--out", str(tmp_path / "out"))
    finally:
        srv.shutdown()
    assert r.returncode == 1, r.stderr
    assert seen["chat"]["return_token_ids"] is True and seen["chat"]["stream"] is False
    assert seen["detokenize"]["skip_special_tokens"] is False
    assert "'Done.' is not returned as content" in r.stdout
    assert "Your server returned:" in r.stdout and "get_weather" in r.stdout and "[wrong:" in r.stdout
    assert "Workaround now: stream these requests" in r.stdout
    assert (tmp_path / "out" / "raw-output.txt").read_text() == raw


def test_sglang_server_parser_from_server(cli, tmp_path):
    # sglang#40739 on 0.5.20: the parser name comes from /model_info; text after the call is dropped.
    raw = "before<tool_call><function=get_weather><parameter=city>Paris</parameter></function></tool_call>after"
    msg = {"role": "assistant", "content": "before", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": '{"city": "Paris"}'}}]}
    srv, url, seen = serve("sglang", raw, msg, version="0.5.20", parser="qwen3_coder")
    try:
        r = cli("sglang", "--server", url, "--request", _req(tmp_path), "--out", str(tmp_path / "out"))
    finally:
        srv.shutdown()
    assert "--tool-call-parser qwen3_coder" in r.stdout, r.stdout + r.stderr
    assert "Your server returned:" in r.stdout


def test_server_without_token_ids(cli, tmp_path):
    srv, url, _ = serve("vllm", "x", {"role": "assistant", "content": "x"}, version="0.9.0", token_ids=False)
    try:
        r = cli("vllm", "--server", url, "--request", _req(tmp_path), "--parser", "hermes",
                "--out", str(tmp_path / "out"))
    finally:
        srv.shutdown()
    assert r.returncode != 0 and "no token ids" in r.stderr


def test_vllm_streaming_exact_deltas(cli, tmp_path):
    # vllm#48347: InternLM2; text and the whole call arrive in one delta (multi-token), the call is lost.
    raw = ('Sure, let me check.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}'
           '<|action_end|>')
    stream = [("Sure,", {"role": "assistant", "content": "Sure,"}),
              (" let me check", {"content": " let me check"}),
              (raw[len("Sure, let me check"):], {"content": "."})]  # "." and the whole call in one delta: call lost
    srv, url, seen = serve("vllm", raw, None, version="0.34.0", stream=stream)
    req = tmp_path / "req.json"
    req.write_text(json.dumps(dict(REQUEST, stream=True)))
    try:
        r = cli("vllm", "--server", url, "--request", str(req), "--parser", "internlm", "--out", str(tmp_path / "o"))
    finally:
        srv.shutdown()
    assert r.returncode == 1, r.stderr
    assert seen["stream"]["return_token_ids"] is True and "chat" not in seen
    assert "Your server streamed:" in r.stdout and "wrong" in r.stdout
    assert "Replay, your 3 deltas:" in r.stdout
    assert "the parser causes it" in r.stdout, r.stdout


def test_contract_required_not_enforced(cli, tmp_path):
    # vllm#53255: tool_choice "required", the model answers in text, finish_reason still says tool_calls.
    msg = {"role": "assistant", "content": "Hello! How can I help?"}
    srv, url, _ = serve("vllm", "Hello! How can I help?", msg, version="0.34.0")
    srv.RequestHandlerClass.finish_reason_value = "tool_calls"
    req = tmp_path / "req.json"
    req.write_text(json.dumps(dict(REQUEST, tool_choice="required")))
    try:
        r = cli("vllm", "--server", url, "--request", str(req), "--parser", "hermes", "--out", str(tmp_path / "o"))
    finally:
        srv.shutdown()
    assert r.returncode == 1
    assert '`tool_choice: "required"` was not enforced' in r.stdout
    assert '`finish_reason` is "tool_calls"' in r.stdout
    assert "try `tool_choice" not in r.stdout.lower()


def test_call_inside_unclosed_thinking(cli, tmp_path):
    # sglang#14433 / vllm#36654: the call sits inside thinking that never ends.
    out = tmp_path / "raw.txt"
    out.write_text('<think>Let me check.\n<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n</tool_call>')
    r = cli("vllm", "--output", str(out), "--parser", "hermes", "--reasoning-parser", "qwen3", "--out", str(tmp_path / "o"))
    assert "inside its thinking and never closed" in r.stdout, r.stdout + r.stderr
