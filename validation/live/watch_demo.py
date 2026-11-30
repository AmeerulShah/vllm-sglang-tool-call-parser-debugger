"""tcdebug watch between the OpenAI Python SDK and vLLM's real server (scripted engine).

    VLLM_SRC=<vllm sources> python validation/live/watch_demo.py
The agent side is the official `openai` client; it only changes its base_url to the proxy.
"""
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = os.environ.get("VLLM_SRC", "")
model = tempfile.mkdtemp(prefix="tiny-model-")
subprocess.run([sys.executable, os.path.join(HERE, "mkmodel.py"), model], check=True, capture_output=True)
work = tempfile.mkdtemp()
# the "model" writes text, then the whole InternLM2 call; the engine emits it in 3 steps (vllm#48347)
json.dump({"chunks": ["Sure,", " let me check",
                      '.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}<|action_end|>']},
          open(os.path.join(work, "script.json"), "w"))
srv = subprocess.Popen([sys.executable, os.path.join(HERE, "realserver.py"), "8061", "internlm", os.path.join(work, "script.json")],
                       env=dict(os.environ, VLLM_TARGET_DEVICE="cpu", PYTHONPATH=SRC, TINY_MODEL=model),
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(180):
    try:
        urllib.request.urlopen("http://127.0.0.1:8061/version", timeout=1)
        break
    except Exception:
        time.sleep(1)
proxy = subprocess.Popen([sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "watch", "--server", "http://127.0.0.1:8061",
                          "--port", "8062", "--parser", "internlm", "--out", os.path.join(work, "reports")],
                         cwd=ROOT, env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (ROOT, SRC) if p),
                                            NO_COLOR="1"), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
for _ in range(120):
    try:
        urllib.request.urlopen("http://127.0.0.1:8062/v1/models", timeout=1)
        break
    except Exception:
        time.sleep(1)

from openai import OpenAI  # noqa: E402
client = OpenAI(base_url="http://127.0.0.1:8062/v1", api_key="x")
tools = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}]
msgs = [{"role": "user", "content": "Weather in Tokyo?"}]
r1 = client.chat.completions.create(model="tiny", messages=msgs, tools=tools)
print("agent, non-streaming:", r1.choices[0].message.content, [t.function.name for t in r1.choices[0].message.tool_calls or []],
      "| token_ids leaked to client:", "token_ids" in r1.choices[0].model_dump())
content, names = "", []
for ch in client.chat.completions.create(model="tiny", messages=msgs, tools=tools, stream=True):
    d = ch.choices[0].delta
    content += d.content or ""
    names += [t.function.name for t in d.tool_calls or [] if t.function and t.function.name]
    assert "token_ids" not in ch.choices[0].model_dump(exclude_none=True), "token_ids leaked"
print("agent, streaming:    ", content, names)
time.sleep(30)  # let the background checks finish
proxy.terminate()
out = proxy.communicate(timeout=60)[0]
srv.terminate()
print("\n--- proxy terminal ---\n" + out)
