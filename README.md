# toolcall-check

**For teams serving open models with tool calling on vLLM or SGLang: toolcall-check tells you, in one command and without a GPU, whether your engine version returns the tool calls your model actually wrote, including when it streams several tokens at a time.**

```bash
pip install toolcall-check            # next to the vLLM or SGLang you run
toolcall-check --engine vllm --parser deepseek_v31
toolcall-check --engine sglang --all  # every supported parser, one table
```

## Why

Agents break when the server mangles a tool call: a call silently dropped, arguments that are not valid JSON, the user's text cut off. In 61,576 issues across 10 serving projects, these parser bugs are the fastest-growing user problem: 4 issues per half-year in early 2024, 292 in late 2026, 778 in total. Most appear only when the server sends several tokens in one stream delta (speculative decoding, MTP, `stream_interval`, async scheduling), which the engines' own tests rarely cover: they stream one token at a time.

## What it does

1. Writes each test case in the model's real output format: Qwen3 and Hermes, Qwen3-Coder, DeepSeek V3 and V3.1, Kimi K2, GLM-4.5 and 4.7, MiniMax-M2, Gemma 4, Mistral, Llama 3, and pythonic.
2. Feeds it to **the engine's own parser code, called the way that version's server calls it**. Non-streaming, it runs once. Streaming, it runs under 27 ways of splitting the output into deltas.
3. Cuts the text only where the model's real tokenizer can. The cuts come from the model's own pre-tokenizer, or from its real tokenizer for Mistral, so every failure is one the model can produce.
4. Checks what a client receives: every call, name, argument and character of text.
5. Shrinks each failure to the exact tokens that must share a delta to trigger it, and writes a report a maintainer can act on: model output, deltas, expected and actual result.

Black-box checkers such as toolcall-conformance query a running server with a live model and take whatever chunking the model happens to produce. toolcall-check needs neither a GPU nor a model, tries every stream split on purpose, and names the exact tokens that trigger each failure.

## What it found

| | Result |
|---|---|
| Bugs users reported, replayed exactly | 15 of 15 fail on the affected versions, 14 with the exact reported symptom; the fixed ones pass on the versions that fixed them |
| The same bugs, found blind by toolcall-check's own test cases | 16 of 16, on the right versions |
| Issue-tracker state that is wrong | 4 closed SGLang issues still reproduce on 0.5.23 (3 were closed by a stale bot). 3 open vLLM issues are already fixed in 0.34.0 |
| Not yet reported (vLLM 0.34.0) | DeepSeek V3/V3.1 cut the text next to a tool call (the same bug is open in SGLang as #42136). Mistral v11+ still puts trailing text into the arguments when streaming, after #48975 fixed only the non-streaming case |

Proof and raw output: [docs/VALIDATION.md](docs/VALIDATION.md). Compatibility matrix (engine version × parser): [docs/MATRIX.md](docs/MATRIX.md).

## Supported

- vLLM: tested on 0.20.2, 0.30.0 and 0.34.0. Each version's own server path is followed.
- SGLang: tested on 0.5.23.
- 13 parsers: `hermes`, `qwen3_coder`, `deepseek_v3`, `deepseek_v31`, `kimi_k2`, `glm45`, `glm47`, `minimax_m2`, `gemma4`, `mistral` (v11+ and pre-v11 tokenizers), `llama3_json`, `pythonic`.

Exit code 0 means every check passed, which makes it usable as a CI gate before an engine upgrade.

License: Apache-2.0.
