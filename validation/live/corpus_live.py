"""The real-output corpus through vLLM's real server: every vLLM entry in validation/real/corpus.py, on each version
it lists, served by realserver.py (scripted engine writing the reported output, 3 tokens per step) and checked with
`tcdebug --server`, without and with streaming.

    python validation/live/corpus_live.py > validation/live/CORPUS-LIVE.md
Needs the vLLM sources of each version (VLLM_SRC_<version> or the defaults below).
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "validation", "real"))
sys.path.insert(0, ROOT)
from corpus import CORPUS  # noqa: E402
from vllm_sglang_tool_call_parser_debugger.formats import FORMATS, PARSER_NAME, SKIPPED  # noqa: E402

SRC = {"0.34.0": "/home/claude/vllm034", "0.30.0": "/home/claude/vsrc/0.30.0", "0.27.1": "/home/claude/vsrc/0.27.1",
       "0.20.2": "/home/claude/vsrc/0.20.2"}


def row(label, out):
    m = re.search(r"  " + re.escape(label) + r"\s+(.*?)(?:  \[|$)", out, re.M)
    return m.group(1).strip() if m else None


def main(only):
    port, total, agree = 8100, 0, 0
    for e in CORPUS:
        if e["engine"] != "vllm" or (only and e["issue"] not in only):
            continue
        fmt = e["parser"]
        extra = sorted(set(re.findall(r"<\|[A-Za-z_\"]+\|>", e["output"])) | ({"<think>", "</think>"} if "think>" in e["output"] else set()))
        markers = [m for m in FORMATS[fmt][1] if len(m) > 1] + extra
        special = (list(markers) if SKIPPED.get(fmt, []) is None else list(SKIPPED.get(fmt) or [])) + \
            [t for t in extra if t.startswith("<|") and t not in FORMATS[fmt][1]]
        work = tempfile.mkdtemp()
        json.dump({"markers": markers, "special": special}, open(os.path.join(work, "extra.json"), "w"))
        model = os.path.join(work, "model")
        subprocess.run([sys.executable, os.path.join(HERE, "mkmodel.py"), model, os.path.join(work, "extra.json")],
                       check=True, capture_output=True)
        json.dump({"text": e["output"], "steps": [3] * 9999}, open(os.path.join(work, "script.json"), "w"))
        versions = os.environ.get("CORPUS_VERSIONS", "").split(",") if os.environ.get("CORPUS_VERSIONS") else e["versions"]
        if os.environ.get("CORPUS_PARSERS") and fmt not in os.environ["CORPUS_PARSERS"].split(","):
            continue
        for v in versions:
            src = os.environ.get("VLLM_SRC_" + v.replace(".", "_"), SRC.get(v)) or f"/home/claude/vsrc/{v}"
            port += 1
            args = [sys.executable, os.path.join(HERE, "realserver.py"), str(port), PARSER_NAME.get(fmt, fmt),
                    os.path.join(work, "script.json")] + ([e["reasoning_parser"]] if e.get("reasoning_parser") else [])
            srv = subprocess.Popen(args, env=dict(os.environ, VLLM_TARGET_DEVICE="cpu", PYTHONPATH=src, TINY_MODEL=model),
                                   stdout=subprocess.DEVNULL, stderr=open(os.path.join(work, f"server-{v}.log"), "w"))
            up = False
            for _ in range(180):
                try:
                    urllib.request.urlopen(f"http://127.0.0.1:{port}/version", timeout=1)
                    up = True
                    break
                except Exception:
                    if srv.poll() is not None:
                        break
                    time.sleep(1)
            lines = []
            for stream in (False, True):
                if not up:
                    lines.append(f"- {'streamed' if stream else 'non-streamed'}: server did not start "
                                 f"({open(os.path.join(work, f'server-{v}.log')).read().strip().splitlines()[-1:]})")
                    continue
                req = {"model": "tiny", "messages": [{"role": "user", "content": "go"}], "tools": e.get("tools") or [
                    {"type": "function", "function": {"name": "get_weather", "parameters": {"type": "object", "properties": {}}}}],
                       "stream": stream}
                if e.get("chat_template_kwargs"):
                    req["chat_template_kwargs"] = e["chat_template_kwargs"]
                json.dump(req, open(os.path.join(work, "request.json"), "w"))
                cmd = [sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "--server", f"http://127.0.0.1:{port}", "--request",
                       os.path.join(work, "request.json"), "--parser", fmt, "--out", os.path.join(work, "out")]
                if e.get("reasoning_parser"):
                    cmd += ["--reasoning-parser", e["reasoning_parser"]] + (["--prompt-think"] if e.get("prompt_think") else [])
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT,
                                   env=dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT, src]), NO_COLOR="1"))
                srv_res = row("Your server streamed:" if stream else "Your server returned:", r.stdout)
                rep = re.search(r"  Replay, your \d+ deltas:\s+(.*?)(?:  \[|$)", r.stdout, re.M)
                rep = rep.group(1).strip() if (rep and stream) else row("Replay, no streaming:", r.stdout)
                ok = srv_res is not None and srv_res == rep and not (rep or "").startswith("crash")
                total += 1
                agree += ok
                head = next((x for x in r.stdout.splitlines() if x[:2] in ("✓ ", "✗ ", "! ")), r.stderr.strip()[-200:])
                lines.append(f"- {'streamed' if stream else 'non-streamed'}: replay {'=' if ok else '≠'} server. "
                             f"Server: `{srv_res}`. Replay: `{rep}`. Verdict: {head[:220]}")
            srv.terminate()
            srv.wait()
            print(f"### {e['issue']} on {v} ({fmt}{' + ' + e['reasoning_parser'] if e.get('reasoning_parser') else ''})\n"
                  + "\n".join(lines) + "\n", flush=True)
    print(f"**Replay equals the real server in {agree} of {total} runs.**")


if __name__ == "__main__":
    main(sys.argv[1:])
