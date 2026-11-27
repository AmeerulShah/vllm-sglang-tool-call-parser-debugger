"""Grade the live transcripts: expected verdict (exit code), and the replay equals what the server sent.

    python validation/live/check.py validation/live/LIVE*.md
"""
import re
import sys

tot = same = ok = 0
for f in sys.argv[1:]:
    for blk in open(f).read().split("### ")[1:]:
        if not re.match(r".*\nexpected: ", blk):
            continue

        def val(label):
            m = re.search(r"  " + re.escape(label) + r"\s+(.*?)(?:  \[|$)", blk, re.M)
            return m.group(1).strip() if m else None
        srv = val("Your server streamed:") or val("Your server returned:")
        rep = re.search(r"  Replay, your \d+ deltas:\s+(.*?)(?:  \[|$)", blk, re.M)
        rep = rep.group(1).strip() if rep else val("Replay, no streaming:")
        exp, code = re.search(r"expected: (.*) · exit (\d)", blk).groups()
        match = srv is not None and srv == rep and not (rep or "").startswith("crash")
        good = (exp == "correct") == (code == "0") and "Traceback" not in blk
        tot, same, ok = tot + 1, same + match, ok + good
        if not (match and good):
            print(f"FAIL {f}: {blk.splitlines()[0]}")
print(f"{tot} runs: expected verdict {ok}/{tot}; replay equals the server {same}/{tot}")
