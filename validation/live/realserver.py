"""vLLM's real OpenAI server (its FastAPI app, chat/tokenize/version routes, parsers, stream processor),
with the model replaced by a scripted engine that emits chosen token ids in chosen groups per step.

    python realserver.py PORT PARSER SCRIPT.json [REASONING_PARSER]
SCRIPT.json: {"text": raw output, "steps": [n_tokens_per_step, ...]} or {"chunks": [text per engine step, ...]}
Needs vLLM's sources importable and its server deps (prometheus-fastapi-instrumentator,
model-hosting-container-standards). VLLM_TARGET_DEVICE=cpu; the platform check is skipped since no model runs.
"""
import asyncio, json, os, sys
os.environ.setdefault("VLLM_TARGET_DEVICE", "cpu")
port, parser, script = int(sys.argv[1]), sys.argv[2], json.load(open(sys.argv[3]))
reasoning = sys.argv[4:5]

import vllm.platforms as _platforms
from vllm.platforms.cpu import CpuPlatform
_platforms._current_platform = CpuPlatform()  # older versions don't honour VLLM_TARGET_DEVICE
CpuPlatform.check_and_update_config = classmethod(lambda cls, c: None)  # no model runs: skip the CPU backend checks
try:
    from vllm.entrypoints.common.cli_args import make_arg_parser
except ImportError:
    try:  # vLLM 0.30
        from vllm.entrypoints.launchers.cli_args import make_arg_parser
    except ImportError:  # vLLM 0.20
        from vllm.entrypoints.openai.cli_args import make_arg_parser
from vllm.utils.argparse_utils import FlexibleArgumentParser
from vllm.engine.arg_utils import AsyncEngineArgs
from vllm.config import VllmConfig
from vllm.renderers import renderer_from_config
from vllm.outputs import RequestOutput, CompletionOutput
from vllm.sampling_params import RequestOutputKind

args = make_arg_parser(FlexibleArgumentParser()).parse_args(
    ["--model", os.environ.get("TINY_MODEL", os.path.join(os.path.dirname(os.path.abspath(__file__)), "model")), "--served-model-name", "tiny",
     "--enable-auto-tool-choice", "--tool-call-parser", parser, "--port", str(port)]
    + (["--reasoning-parser", reasoning[0]] if reasoning else []))
ea = AsyncEngineArgs.from_cli_args(args)
mc = ea.create_model_config()
if hasattr(ea, "create_structured_outputs_config"):  # merges --reasoning-parser, as vLLM's engine config does
    args.structured_outputs_config = ea.create_structured_outputs_config()
elif getattr(ea, "structured_outputs_config", None) is not None and getattr(ea, "reasoning_parser", None):
    ea.structured_outputs_config.reasoning_parser = ea.reasoning_parser
    args.structured_outputs_config = ea.structured_outputs_config
vc = VllmConfig(model_config=mc)
renderer = renderer_from_config(vc)
tok = renderer.get_tokenizer() if hasattr(renderer, "get_tokenizer") else renderer.tokenizer
if script.get("chunks"):
    parts = [tok.encode(c, add_special_tokens=False) for c in script["chunks"]]
    IDS, STEPS = [i for p in parts for i in p], [len(p) for p in parts]
else:
    IDS = tok.encode(script["text"], add_special_tokens=False)
    STEPS = script.get("steps") or [1] * len(IDS)


class ScriptedEngine:
    vllm_config, model_config, renderer = vc, mc, renderer
    input_processor = None
    is_running, is_stopped, errored, dead_error = True, False, False, None

    async def get_supported_tasks(self):
        return ("generate",)

    async def check_health(self):
        return None

    def check_admission(self, n=1, request_id=None):
        return None

    async def abort(self, *a, **k):
        return None

    async def is_tracing_enabled(self):
        return False

    async def generate(self, prompt, sampling_params, request_id, **kw):
        skip = sampling_params.skip_special_tokens
        delta = sampling_params.output_kind == RequestOutputKind.DELTA
        pos, prev_text = 0, ""
        bounds = []
        for n in STEPS:
            bounds.append((pos, min(pos + n, len(IDS))))
            pos += n
        for k, (a, b) in enumerate(bounds):
            done = k == len(bounds) - 1
            text = tok.decode(IDS[:b], skip_special_tokens=skip)
            if text.endswith("\ufffd") and not done:  # incomplete UTF-8: hold the text back, as vLLM's detokenizer does
                text = prev_text
            if delta:
                out = CompletionOutput(0, text[len(prev_text):], IDS[a:b], None, None,
                                       finish_reason="stop" if done else None)
            elif done:
                out = CompletionOutput(0, text, IDS[:b], None, None, finish_reason="stop")
            else:
                continue
            prev_text = text
            yield RequestOutput(request_id, None, [1, 2, 3], None, [out], finished=done)
            await asyncio.sleep(0)


async def main():
    import uvicorn
    try:
        from vllm.entrypoints.launchers.app import build_app
        from vllm.entrypoints.launchers.api_server.app_state import init_app_state
    except ImportError:  # vLLM 0.20
        from vllm.entrypoints.openai.api_server import build_app, init_app_state
    eng = ScriptedEngine()
    app = build_app(args, ("generate",), mc)
    await init_app_state(eng, app.state, args, ("generate",))
    await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()

asyncio.run(main())
