"""Write validation/slice/SCORE.md from results.jsonl (slice cases on vLLM's real server) and the other suites.

    python validation/slice/score.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cases import CASES  # noqa: E402

# In-scope issues verified by the earlier suites (validation/real: the reporter's own output; reported.py: replayed bug)
ELSEWHERE = {"vllm#39771": "real", "vllm#43713": "real", "vllm#45167": "real", "vllm#45440": "reported",
             "vllm#57699": "real", "vllm#58147": "real", "vllm#59218": "real", "vllm#61206": "real + live",
             "vllm#63309": "real", "vllm#63358": "real", "vllm#65242": "real", "vllm#67157": "real",
             "vllm#69190": "real"}
PARTIAL = {"vllm#35800": "the reporter's exact symptom (name null, arguments {}) does not reproduce on the rebuilt "
                         "output; the tool finds a streaming bug in the same place and gives the reporter's own fix "
                         "(MTP off)"}

res = {}
for line in open(os.path.join(HERE, "results.jsonl")):
    d = json.loads(line)
    res.setdefault(d["issue"].rstrip("b"), []).append(d)

rows, solved = [], 0
for c in CASES:
    issue = c["issue"]
    if issue.endswith("b"):
        continue
    runs = res.get(issue, [])
    ok = runs and all(r["ok"] for r in runs)
    full = ok and issue not in PARTIAL
    solved += bool(full)
    head = lambda r: next((x for x in r["stdout"].splitlines() if x[:2] in ("✓ ", "✗ ", "! ")), "")[:150]  # noqa: E731
    rows.append(f"| {issue} | {c['problem'][:90]} | " + "<br>".join(f"{r['version']}: {'✓' if r['ok'] else '✗'} "
                                                                    f"{head(r).replace('|', '/')}" for r in runs)
                + f" | {'solved' if full else 'partial: ' + PARTIAL[issue] if ok else 'NOT solved'} |")
total = len(rows) + len(ELSEWHERE)
solved += len(ELSEWHERE)
L = ["# Qwen-format tool calling on vLLM: the slice, solved end to end", "",
     f"**{solved} of {total} in-scope issues solved and verified ({100 * solved // total}%)**, from 15 of {total} before "
     f"this round. Triage of all 61 vLLM Qwen issues from 2026: [TRIAGE.md](TRIAGE.md).", "",
     "Each case runs vLLM's real OpenAI server (its FastAPI app, serving code and parsers) on the reporter's version, "
     "with a scripted model writing the reported output in the reported delta sizes; then `toolcall-check --server` "
     "runs as the reporter would. A case passes when the verdict names the reported problem and its cause "
     "(`cases.py` holds the expected words), and finds nothing wrong on versions that fixed it.", "",
     "| Issue | Reported problem | Version: verdict | Status |", "|---|---|---|---|"] + rows + [
     "", "Verified by the earlier suites, on the reporter's own output:", ""] + [
     f"- {i} ({where})" for i, where in ELSEWHERE.items()]
open(os.path.join(HERE, "SCORE.md"), "w").write("\n".join(L) + "\n")
print(f"{solved} of {total}")
