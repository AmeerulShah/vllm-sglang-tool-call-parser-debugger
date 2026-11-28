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
CpuPlatform.import_kernels = classmethod(lambda cls: None)  # no compiled kernels in a sources-only install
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
try:
    from vllm.renderers import renderer_from_config
except ImportError:  # vLLM 0.13-0.14: no renderer; the server takes the tokenizer from the engine client
    renderer_from_config = None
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
import inspect as _inspect
if renderer_from_config is None:
    from vllm.tokenizers.registry import cached_tokenizer_from_config
    import types as _types
    renderer = _types.SimpleNamespace(tokenizer=cached_tokenizer_from_config(mc))
else:
    _rarg = next(iter(_inspect.signature(renderer_from_config).parameters))
    renderer = renderer_from_config(mc if _inspect.signature(renderer_from_config).parameters[_rarg].annotation in ("ModelConfig",) else vc)
tok = renderer.get_tokenizer() if hasattr(renderer, "get_tokenizer") else renderer.tokenizer
if script.get("chunks"):
    parts = [tok.encode(c, add_special_tokens=False) for c in script["chunks"]]
    IDS, STEPS = [i for p in parts for i in p], [len(p) for p in parts]
else:
    IDS = tok.encode(script["text"], add_special_tokens=False)
    STEPS = script.get("steps") or [1] * len(IDS)
# The rendered prompt's ids as the server reports them; "prompt_tail" ends it as a chat template would
# (e.g. "<think>\n" opens the thinking, "<think>\n\n</think>\n\n" closes it).
FINISH = script.get("finish", "stop")  # "length": cut off by max_tokens
PROMPT_IDS = [1, 2, 3] + (tok.encode(script["prompt_tail"], add_special_tokens=False) if script.get("prompt_tail") else [])


class _Inputs:  # 0.16 asks an input processor for the engine request; the scripted engine ignores it
    def __init__(self, t):
        self.tokenizer = t

    def process_inputs(self, request_id, prompt, *a, **k):
        import types
        return types.SimpleNamespace(prompt=prompt, prompt_token_ids=PROMPT_IDS, request_id=request_id)


import importlib.util as _ilu
_eng = os.path.join(os.path.dirname(_ilu.find_spec("vllm").origin), "entrypoints", "openai", "engine", "serving.py")
_eng_old = os.path.join(os.path.dirname(_ilu.find_spec("vllm").origin), "entrypoints", "openai", "serving_engine.py")
_NEEDS_INPUTS = any(os.path.exists(f) and "self.input_processor.process_inputs(" in open(f).read() for f in (_eng, _eng_old))


class ScriptedEngine:
    vllm_config, model_config, renderer = vc, mc, renderer
    input_processor = _Inputs(tok) if _NEEDS_INPUTS else None
    io_processor = None  # 0.19
    is_running, is_stopped, errored, dead_error = True, False, False, None

    async def get_tokenizer(self, *a, **k):  # 0.13-0.14
        return tok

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
        # vLLM's detokenizer holds back the last len(longest stop string) - 1 characters until the end
        stops = [x for x in (sampling_params.stop or []) if x]
        hold = max(map(len, stops)) - 1 if stops and not sampling_params.include_stop_str_in_output else 0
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
            if hold and not done:
                text = text[:max(len(prev_text), len(text) - hold)]
            if delta:
                out = CompletionOutput(0, text[len(prev_text):], IDS[a:b], None, None,
                                       finish_reason=FINISH if done else None)
            elif done:
                out = CompletionOutput(0, text, IDS[:b], None, None, finish_reason=FINISH)
            else:
                continue
            prev_text = text
            yield RequestOutput(request_id, None, PROMPT_IDS, None, [out], finished=done)
            await asyncio.sleep(0)


async def main():
    import uvicorn
    try:
        from vllm.entrypoints.launchers.app import build_app
        from vllm.entrypoints.launchers.api_server.app_state import init_app_state
    except ImportError:  # vLLM 0.20
        from vllm.entrypoints.openai.api_server import build_app, init_app_state
    eng = ScriptedEngine()
    import inspect
    n = len(inspect.signature(build_app).parameters)
    app = build_app(*[args, ("generate",), mc][:min(n, 3)])
    m = len(inspect.signature(init_app_state).parameters)
    await init_app_state(*[eng, app.state, args, ("generate",)][:min(m, 4)])
    await uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")).serve()

asyncio.run(main())
