import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Engine sources: the installed engine by default; CI and local runs can point at unpacked wheels instead.
PATHS = {"vllm": os.environ.get("TOOLCALL_CHECK_VLLM_PATH", ""), "sglang": os.environ.get("TOOLCALL_CHECK_SGLANG_PATH", "")}


def _env(engine):
    extra = [p for p in PATHS[engine].split(os.pathsep) if p]
    return dict(os.environ, PYTHONPATH=os.pathsep.join([ROOT] + extra), NO_COLOR="1")


def has_engine(engine):
    r = subprocess.run([sys.executable, "-c", f"import vllm_sglang_tool_call_parser_debugger.{engine}_driver"], env=_env(engine),
                       capture_output=True)
    return r.returncode == 0


@pytest.fixture
def cli():
    def run(engine, *args):
        if not has_engine(engine):
            pytest.skip(f"{engine} not importable")
        return subprocess.run([sys.executable, "-m", "vllm_sglang_tool_call_parser_debugger.cli", *args], env=_env(engine),
                              capture_output=True, text=True, timeout=900)
    return run
