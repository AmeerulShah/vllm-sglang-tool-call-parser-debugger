"""Write validation/real/SCORE.md from results.jsonl (the tool's verdicts) and grades.py (my reading of each).

    python validation/real/score.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from corpus import CORPUS  # noqa: E402
from grades import GRADES  # noqa: E402

res = {}
for line in open(os.path.join(HERE, "results.jsonl")):
    d = json.loads(line)
    res.setdefault(d["issue"], []).append(d)

n_pass = sum(GRADES[c["issue"]][0] == "PASS" for c in CORPUS)
L = ["# Real model outputs from GitHub issues", "",
     f"Each row is a tool-call issue that posts the model's exact output. `toolcall-check --output` ran on it with the "
     f"reporter's parser, on the reporter's engine version or the nearest one available (and on a fixed version "
     f"where there is one). Grade: does the verdict name the problem the issue reports?", "",
     f"**{n_pass} of {len(CORPUS)} PASS.**", "",
     "| Issue | Parser | Reported problem | Version: verdict | Grade |", "|---|---|---|---|---|"]
for c in CORPUS:
    owner, num = c["issue"].split("#")
    url = f"https://github.com/{'vllm-project/vllm' if owner == 'vllm' else 'sgl-project/sglang'}/issues/{num}"
    runs = "<br>".join(f"{d['version']}: {d['verdict'][:160].replace('|', '/')}" for d in res.get(c["issue"], []))
    g, why = GRADES[c["issue"]]
    L.append(f"| [{c['issue']}]({url}) | {c['parser']} | {c['problem']} | {runs} | {g}: {why} |")
open(os.path.join(HERE, "SCORE.md"), "w").write("\n".join(L) + "\n")
print(f"{n_pass}/{len(CORPUS)}")
