"""Run tcdebug's --output diagnosis on every corpus entry, on each version listed.

    python validation/real/run.py [issue ...]     # writes validation/real/results.jsonl
Each (entry, version) runs in its own process with that version's engine sources on PYTHONPATH.
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SRC = {("vllm", "0.34.0"): "/home/claude/vllm034", ("vllm", "0.30.0"): "/home/claude/vsrc/0.30.0",
       ("vllm", "0.20.2"): "/home/claude/vsrc/0.20.2", ("sglang", "0.5.23"): "/home/claude/sgsrc/0.5.23"}
for v in os.listdir("/home/claude/vsrc"):
    SRC.setdefault(("vllm", v), f"/home/claude/vsrc/{v}")
for v in os.listdir("/home/claude/sgsrc"):
    SRC.setdefault(("sglang", v), f"/home/claude/sgsrc/{v}")

CHILD = r'''
import json, sys, logging
logging.disable(logging.CRITICAL)
sys.path.insert(0, %(root)r)
sys.path.insert(0, %(here)r)
from cases import CASES as CORPUS
e = [c for c in CORPUS if c["issue"] == %(issue)r][0]
if %(engine)r == "sglang":
    from vllm_sglang_tool_call_parser_debugger import sglang_driver as E
else:
    from vllm_sglang_tool_call_parser_debugger import vllm_driver as E
from vllm_sglang_tool_call_parser_debugger.diagnose import diagnose
E.set_request_options(reasoning_parser=e.get("reasoning_parser"), prompt_think=e.get("prompt_think", False),
                      chat_template_kwargs=e.get("chat_template_kwargs") or ({"enable_thinking": True} if e.get("reasoning_parser") else None))
if not E.supports(e["parser"]):
    print(json.dumps({"verdict": "parser not in this version", "advice": []})); sys.exit()
r = diagnose(E, e["parser"], e["output"], e.get("tools"))
print(json.dumps({"verdict": r["verdict"], "advice": r["advice"], "ns": r["non_streaming"],
                  "streaming": [{"errors": s["errors"][:2], "shared": s["shared"][:2], "splits": len(s["splits_failed"])} for s in r["streaming"]]},
                 default=str, ensure_ascii=False))
'''

sys.path.insert(0, HERE)
from cases import CASES as CORPUS  # noqa: E402

only = set(sys.argv[1:])
out = open(os.path.join(HERE, "results.jsonl"), "a" if only else "w")
for e in CORPUS:
    if only and e["issue"] not in only:
        continue
    for v in e["versions"]:
        src = SRC.get((e["engine"], v))
        if not src:
            print(f"{e['issue']} {v}: sources missing"); continue
        code = CHILD % {"root": ROOT, "here": HERE, "issue": e["issue"], "engine": e["engine"]}
        p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=900,
                           env=dict(os.environ, PYTHONPATH=src + (":/home/claude/stubs" if e["engine"] == "sglang" else "")))
        line = (p.stdout.strip().splitlines() or [""])[-1]
        try:
            res = json.loads(line)
        except Exception:
            res = {"verdict": "RUN ERROR: " + (p.stderr.strip().splitlines() or ["?"])[-1][:200]}
        rec = {"issue": e["issue"], "engine": e["engine"], "version": v, "parser": e["parser"],
               "problem": e["problem"], **res}
        out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush()
        print(f"{e['issue']:12s} {v:7s} | {e['problem'][:60]:60s} | {res['verdict'][:230]}")
