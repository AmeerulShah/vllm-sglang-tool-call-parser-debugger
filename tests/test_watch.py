"""watch: the proxy passes responses through unchanged (token ids removed) and checks them in the background."""
import json
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from conftest import _env, has_engine
from mock_server import serve
import pytest

RAW = ('Sure, let me check.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}'
       '<|action_end|>')
TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=60).read().decode()


def test_watch_flags_the_streamed_response(tmp_path):
    if not has_engine("vllm"):
        pytest.skip("vllm not importable")
    msg = {"role": "assistant", "content": "Sure, let me check.", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "get_weather", "arguments": '{"city": "Tokyo"}'}}]}
    stream = [("Sure,", {"role": "assistant", "content": "Sure,"}), (" let me check", {"content": " let me check"}),
              (RAW[len("Sure, let me check"):], {"content": "."})]
    srv, url, _ = serve("vllm", RAW, msg, version="0.34.0", stream=stream)
    port = _free_port()
    proxy = subprocess.Popen([sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "watch", "--server", url, "--port", str(port),
                              "--parser", "internlm", "--out", str(tmp_path)], env=_env("vllm"),
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    lines = []
    threading.Thread(target=lambda: [lines.append(x) for x in proxy.stdout], daemon=True).start()
    try:
        for _ in range(120):
            if any("Point your agent" in x for x in lines):
                break
            time.sleep(0.5)
        base = f"http://127.0.0.1:{port}/v1/chat/completions"
        req = {"model": "m", "messages": [{"role": "user", "content": "hi"}], "tools": TOOLS}
        body = json.loads(_post(base, req))
        assert body["choices"][0]["message"]["tool_calls"][0]["function"]["name"] == "get_weather"
        assert "token_ids" not in body["choices"][0]
        sse = _post(base, dict(req, stream=True))
        assert '"content": "."' in sse and "token_ids" not in sse
        for _ in range(240):
            if sum(x.startswith(("✓", "!", "✗", "·")) for x in lines) >= 2:
                break
            time.sleep(0.5)
    finally:
        proxy.terminate()
        srv.shutdown()
    out = "".join(lines)
    assert "! #1 your client got it right" in out, out
    assert "✗ #2" in out and "the internlm parser causes it" in out, out
    assert (tmp_path / "request-0002" / "raw-output.txt").read_text() == RAW


def test_watch_sglang_stream_contract(tmp_path):
    # sglang#7048: the second streamed call never gets an id. SGLang streams no token ids, so only the contract is checked.
    if not has_engine("sglang"):
        pytest.skip("sglang not importable")
    tc = lambda i, name, cid: {"tool_calls": [{"index": i, "id": cid, "type": "function",  # noqa: E731
                                               "function": {"name": name, "arguments": '{"city": "Paris"}'}}]}
    stream = [("a", tc(0, "get_weather", "call_1")), ("b", tc(1, "get_weather", None))]
    srv, url, _ = serve("sglang", "ab", None, version="0.5.23", parser="hermes", stream=stream)
    port = _free_port()
    proxy = subprocess.Popen([sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "watch", "--server", url, "--port", str(port),
                              "--out", str(tmp_path)], env=_env("sglang"), stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
    lines = []
    threading.Thread(target=lambda: [lines.append(x) for x in proxy.stdout], daemon=True).start()
    try:
        for _ in range(120):
            if any("Point your agent" in x for x in lines):
                break
            time.sleep(0.5)
        _post(f"http://127.0.0.1:{port}/v1/chat/completions",
              {"model": "m", "messages": [{"role": "user", "content": "hi"}], "tools": TOOLS, "stream": True})
        for _ in range(60):
            if any("#1" in x for x in lines):
                break
            time.sleep(0.5)
    finally:
        proxy.terminate()
        srv.shutdown()
    assert "came back without an `id`" in "".join(lines), "".join(lines)
