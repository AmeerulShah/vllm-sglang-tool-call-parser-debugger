"""Run every slice case through vLLM's real server (scripted model) and `tcdebug --server`; grade the verdict.

    python validation/slice/run.py [ISSUE ...]   ->  results.jsonl (one line per case and version) and a summary
Version sources: /home/claude/vsrc/<version> (Python sources from the wheel) or VLLM_SRC_<0_30_0>=path.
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
LIVE = os.path.join(ROOT, "validation", "live")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from cases import CASES  # noqa: E402
from vllm_sglang_tool_call_parser_debugger.formats import FORMATS, PARSER_NAME, SKIPPED  # noqa: E402

SRC = {"0.34.0": "/home/claude/vllm034"}


def src(v):
    return os.environ.get("VLLM_SRC_" + v.replace(".", "_")) or SRC.get(v) or f"/home/claude/vsrc/{v}"


def model_for(case, work):
    fmt = case["parser"]
    text = case.get("output") or "".join(case.get("chunks") or [])
    extra = sorted(set(re.findall(r"<\|[A-Za-z_]+\|>", text)) | {"<think>", "</think>"})
    markers = [m for m in FORMATS[fmt][1] if len(m) > 1] + extra
    special = (list(markers) if SKIPPED.get(fmt, []) is None else list(SKIPPED.get(fmt) or [])) + \
        [t for t in extra if t.startswith("<|") and t not in FORMATS[fmt][1]]
    json.dump({"markers": markers, "special": special}, open(os.path.join(work, "extra.json"), "w"))
    model = os.path.join(work, "model")
    subprocess.run([sys.executable, os.path.join(LIVE, "mkmodel.py"), model, os.path.join(work, "extra.json")],
                   check=True, capture_output=True)
    return model


def script_for(case):
    s = {"finish": case.get("finish", "stop")}
    if case.get("prompt_tail"):
        s["prompt_tail"] = case["prompt_tail"]
    if case.get("chunks"):
        s["chunks"] = case["chunks"]
    else:
        s["text"] = case["output"]
        st = case.get("steps", 1)
        s["steps"] = [st] * 9999 if isinstance(st, int) else st
    return s


def request_for(case):
    req = {"model": "tiny", "messages": [{"role": "user", "content": "go"}], "tools": case["tools"],
           "stream": bool(case.get("stream"))}
    req.update(case.get("request") or {})
    return req


def start(port, case, version, work, model):
    args = [sys.executable, os.path.join(LIVE, "realserver.py"), str(port), PARSER_NAME.get(case["parser"], case["parser"]),
            os.path.join(work, "script.json")] + ([case["reasoning_parser"]] if case.get("reasoning_parser") else [])
    log = os.path.join(work, f"server-{version}.log")
    srv = subprocess.Popen(args, env=dict(os.environ, VLLM_TARGET_DEVICE="cpu", PYTHONPATH=src(version), TINY_MODEL=model),
                           stdout=subprocess.DEVNULL, stderr=open(log, "w"))
    for _ in range(240):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/version", timeout=1)
            return srv, None
        except Exception:
            if srv.poll() is not None:
                break
            time.sleep(1)
    srv.terminate()
    return None, open(log).read().strip().splitlines()[-1:]


def main(only):
    port = 8400
    out = open(os.path.join(HERE, "results.jsonl" if not only else "results-partial.jsonl"), "w")
    total = passed = 0
    for case in CASES:
        if only and case["issue"] not in only:
            continue
        work = tempfile.mkdtemp(prefix="slice-")
        model = model_for(case, work)
        json.dump(script_for(case), open(os.path.join(work, "script.json"), "w"))
        json.dump(request_for(case), open(os.path.join(work, "request.json"), "w"))
        for v in case["versions"]:
            port += 1
            srv, err = start(port, case, v, work, model)
            if srv is None:
                res = {"issue": case["issue"], "version": v, "ok": False, "stdout": f"server did not start: {err}"}
            else:
                cmd = [sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", "--server", f"http://127.0.0.1:{port}", "--request",
                       os.path.join(work, "request.json"), "--out", os.path.join(work, f"out-{v}")]
                if case.get("reasoning_parser"):
                    cmd += ["--reasoning-parser", case["reasoning_parser"]]
                if case.get("give_parser", True):
                    cmd += ["--parser", case["parser"]]
                r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, timeout=900,
                                   env=dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT, src(v)]), NO_COLOR="1"))
                srv.terminate()
                srv.wait()
                text = r.stdout + r.stderr
                if v in case.get("fixed", ()):  # fixed in this version: nothing may be found wrong
                    missing = [] if r.returncode == 0 else ["a clean pass (fixed in this version)"]
                else:
                    missing = [e for e in case["expect"] if not re.search(e, text, re.I)]
                    shape = r"^  Note: " if case.get("kind") == "note" else r"^(✗|!) |^  Why: "
                    if not re.search(shape, r.stdout, re.M):
                        missing.append("a Note line" if case.get("kind") == "note" else "a ✗/! verdict or a Why line")
                res = {"issue": case["issue"], "version": v, "ok": not missing, "missing": missing, "code": r.returncode,
                       "stdout": r.stdout, "stderr": r.stderr[-1500:]}
            total += 1
            passed += res["ok"]
            out.write(json.dumps(res, ensure_ascii=False) + "\n")
            out.flush()
            head = next((x for x in res["stdout"].splitlines() if x[:2] in ("✓ ", "✗ ", "! ")), res["stdout"][-200:])
            print(f"{'PASS' if res['ok'] else 'FAIL'} {case['issue']} {v}: {head[:200]}", flush=True)
    print(f"\n{passed} of {total} case-version runs name the reported problem.")


if __name__ == "__main__":
    main(set(sys.argv[1:]))
