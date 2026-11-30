"""tcdebug --server against vLLM's real OpenAI server (validation/live/realserver.py), one server per scenario.

    VLLM_SRC=<vllm sources> python validation/live/scenarios.py [name-filter ...] > validation/live/LIVE.txt

Each scenario scripts what the "model" emits and how the engine groups tokens into steps. Everything else is
vLLM's own code: chat route, chat template, parser, stream processor, /detokenize, /version.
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
sys.path.insert(0, os.path.join(ROOT, "validation", "real"))
from corpus import CORPUS  # noqa: E402

SRC = os.environ.get("VLLM_SRC", "")
W = {"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]}}}
CALL = '<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n</tool_call>'
DS = ['<｜tool▁calls▁begin｜>', '<｜tool▁call▁begin｜>', 'get_weather', '<｜tool▁sep｜>{"city": "Paris"}<｜tool▁call▁end｜>',
      '<｜tool▁calls▁end｜>']


def corpus(i):
    return next(c for c in CORPUS if c["issue"] == i)


def one_per_step(chunks):
    return {"text": "".join(chunks), "steps": [1] * 999}


# (name, parser, script, tools, stream, what a correct tool must say)
S = [
    ("correct call, no streaming", "hermes", {"text": "Sure, let me check." + CALL}, [W], False, "correct"),
    ("correct call, 4 tokens per step (as with MTP)", "hermes", {"text": "Sure, let me check." + CALL, "steps": [4] * 99},
     [W], True, "correct"),
    ("text after the call, no streaming", "hermes", {"text": CALL + "\nDone."}, [W], False, "text lost"),
    ("vllm#65242: key after arguments, streamed", "hermes", one_per_step([corpus("vllm#65242")["output"]]),
     corpus("vllm#65242")["tools"], True, "streamed arguments invalid"),
    ("vllm#63309: stray <tool_call> in prose, streamed", "hermes", one_per_step([corpus("vllm#63309")["output"]]),
     corpus("vllm#63309")["tools"], True, "streamed text cut"),
    ("vllm#65774: repeated parameter, streamed", "qwen3_coder", one_per_step([corpus("vllm#65774")["output"]]),
     corpus("vllm#65774")["tools"], True, "streamed arguments invalid"),
    ("vllm#48347: text and call in one step", "internlm",
     {"chunks": ["Sure,", " let me check",
                 '.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}<|action_end|>']},
     [W], True, "call lost (multi-token step)"),
    ("vllm#48020: DeepSeek V3.1, call body and end token in one step", "deepseek_v31", {"chunks": DS}, [W], True,
     "call lost (multi-token step)"),
    ("same DeepSeek V3.1 output, 1 token per step", "deepseek_v31", one_per_step(DS), [W], True,
     "server correct this time; at risk when several tokens share a delta"),
    ("reasoning: qwen3 + hermes, thinking then a call, 3 tokens per step", "hermes",
     {"text": "<think>The user wants the weather.</think>\n\n" + CALL, "steps": [3] * 99}, [W], True,
     {"0.20": "server correct this time; at risk: thinking cut when its end shares a delta with </think>",
      "": "correct"}, "qwen3"),
    ("reasoning: last thinking token and </think> in one step", "hermes",
     {"chunks": ["<think>", "The user wants the weather", ".</think>", "\n\n", CALL]}, [W], True,
     {"0.20": "thinking cut (multi-token step)", "": "correct"}, "qwen3"),
    ("vllm#58147: qwen3 + qwen3_coder, quoted markup inside the thinking", "qwen3_coder",
     one_per_step([corpus("vllm#58147")["output"]]), corpus("vllm#58147")["tools"], True,
     "call to a tool not in the request", "qwen3"),
    ("new: DeepSeek V3.1 text end and call start in one step", "deepseek_v31",
     {"chunks": ["Let me check that", " for you." + DS[0] + DS[1], "get_weather", "<｜tool▁sep｜>", '{"city": "Paris"}',
                 "<｜tool▁call▁end｜>", DS[4]]}, [W], True, "text cut (multi-token step)"),
]


def main(only):
    model = tempfile.mkdtemp(prefix="tiny-model-")
    subprocess.run([sys.executable, os.path.join(HERE, "mkmodel.py"), model], check=True, capture_output=True)
    port = 8040
    for name, parser, script, tools, stream, expect, *rp in S:
        if only and not any(o in name for o in only):
            continue
        port += 1
        work = tempfile.mkdtemp()
        json.dump(script, open(os.path.join(work, "script.json"), "w"))
        srv = subprocess.Popen([sys.executable, os.path.join(HERE, "realserver.py"), str(port), parser,
                                os.path.join(work, "script.json")] + rp,
                               env=dict(os.environ, VLLM_TARGET_DEVICE="cpu", PYTHONPATH=SRC, TINY_MODEL=model),
                               stdout=subprocess.DEVNULL, stderr=open(os.path.join(work, "server.log"), "w"))
        for _ in range(180):
            try:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/version", timeout=1)
                break
            except Exception:
                time.sleep(1)
        req = {"model": "tiny", "messages": [{"role": "user", "content": "go"}], "tools": tools, "stream": stream}
        json.dump(req, open(os.path.join(work, "request.json"), "w"))
        r = subprocess.run([sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "--server", f"http://127.0.0.1:{port}",
                            "--request", os.path.join(work, "request.json"), "--out", os.path.join(work, "out")],
                           capture_output=True, text=True, cwd=ROOT,
                           env=dict(os.environ, PYTHONPATH=os.pathsep.join(p for p in (ROOT, SRC) if p), NO_COLOR="1"))
        srv.terminate()
        srv.wait()
        if isinstance(expect, dict):  # some bugs exist only in some versions
            v = r.stdout.split(" · ")[1].split()[-1] if " · " in r.stdout else ""
            expect = next(e for k, e in expect.items() if v.startswith(k))
        print(f"### {name}\nexpected: {expect} · exit {r.returncode}\n\n```text\n{r.stdout.strip()}\n{r.stderr[-600:]}```\n",
              flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
