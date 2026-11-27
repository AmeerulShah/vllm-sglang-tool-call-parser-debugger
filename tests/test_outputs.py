"""--output on real model outputs from GitHub issues (validation/real/corpus.py), on vLLM."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "validation", "real"))
from corpus import CORPUS  # noqa: E402

# issue -> a phrase the verdict must contain (from the grades in validation/real)
EXPECT = {
    "vllm#17161": "in hermes's format, not llama3_json's",
    "vllm#59218": "'Done.' is not returned as content",
    "vllm#57541": "quoted",
    "vllm#65242": "not valid JSON",
    "vllm#48347": "several tokens share a delta",
}


@pytest.mark.parametrize("issue", sorted(EXPECT))
def test_real_output(cli, tmp_path, issue):
    e = next(c for c in CORPUS if c["issue"] == issue)
    out = tmp_path / "raw.txt"
    out.write_text(e["output"])
    args = ["--output", str(out), "--parser", e["parser"], "--out", str(tmp_path / "o"), "--markdown"]
    if e.get("tools"):
        import json
        (tmp_path / "tools.json").write_text(json.dumps(e["tools"]))
        args += ["--tools", str(tmp_path / "tools.json")]
    r = cli("vllm", *args)
    assert r.returncode == 1 and EXPECT[issue] in r.stdout, r.stdout[:2000] + r.stderr[-2000:]
