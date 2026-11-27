import sys, json
sys.path.insert(0, "/home/claude/vllm034")
from toolcheck.cases import CASES, TOOLS
from toolcheck.formats import FORMATS, PARSER_NAME, CANNOT
from toolcheck.chunking import STRATEGIES
from toolcheck.vllm_driver import check
names = sys.argv[1].split(",")
for name in names:
    fmt, markers = FORMATS[name]
    tot = bad = 0
    for case in CASES:
        cannot = CANNOT.get(name, ())
        if case.calls and ((case.before and "text-before" in cannot) or (case.after and "text-after" in cannot)):
            continue
        text, res = check(PARSER_NAME.get(name, name), fmt, markers, case, STRATEGIES, TOOLS)
        for strat, errs in res:
            tot += 1
            if errs:
                bad += 1
                print(f"[{name}] {case.id:18s} {strat:22s} {errs[0][:150]}")
    print(f"== {name}: {bad}/{tot} runs wrong")
