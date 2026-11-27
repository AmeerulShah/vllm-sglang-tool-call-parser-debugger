# toolcall-check

**For teams serving open models with tool calling on vLLM or SGLang: toolcall-check tells you, in one command and without a GPU, why your agent's tool calls come back wrong, and what to do about it.**

```bash
pip install toolcall-check     # next to the vLLM or SGLang you run

# My agent misbehaves: check the model's real output against my parser
toolcall-check --engine vllm --parser qwen3_coder --output raw.txt
#   or straight from a response to a request sent with "return_token_ids": true
toolcall-check --engine vllm --parser qwen3_coder --response resp.json --tokenizer Qwen/Qwen3-Coder-30B-A3B-Instruct

# Before upgrading the engine: is tool calling right for my parser, streaming included?
toolcall-check --engine vllm --parser deepseek_v31
toolcall-check --engine sglang --all
```

## Why

Agents break when the server mangles a tool call: a call is silently dropped, the arguments are not valid JSON, the thinking leaks into the answer, or the text is cut off. Across 61,576 issues in 10 serving projects, this is the fastest-growing user problem: 4 issues per half-year in early 2024, 292 in late 2026, 778 in total. Many of these bugs appear only when the server sends several tokens in one stream delta (speculative decoding, MTP, `stream_interval`, async scheduling). The engines' own tests rarely cover that case, because they stream one token at a time.

## What it does

**`--output`: your own output.** Give it the raw text your model produced, with special tokens kept, and the parser your server uses. The easiest way to get that text: send the failing request again with `"return_token_ids": true`, save the response, and pass it as `--response resp.json --tokenizer <model>`. The tool tells you which of these it is, with the fix:
- The parser loses part of your output: a call, a parameter or text, with or without streaming.
- Streaming changes the result. You get the exact tokens that trigger it, and the workaround (`"stream": false`, or `--stream-interval 1` without speculative decoding).
- The output is in another model family's format, so you should serve with `--tool-call-parser X` instead.
- The call's start marker was stripped, so you should send `"skip_special_tokens": false`.
- The model wrote no tool call at all. That's a prompt or model issue, not the server.

Add `--reasoning-parser` to check where the thinking ends.

**`--parser` / `--all`: your engine version.** It runs test cases written in each model's real format through the engine's own parser code, the way that version's server calls it. Each case runs once without streaming and under 27 ways of splitting the stream. Every failure is shrunk to the tokens that trigger it, and the report includes the workaround.

**Why the results hold:**
- Text is cut only where the model's real tokenizer cuts it.
- Each marker is kept or dropped exactly as the model's tokenizer does.
- Each engine version is driven along its own serving code path.

Black-box checkers such as toolcall-conformance query a running server with a live model. They need a GPU, they get whatever chunking the model happens to produce, and they can't say which tokens caused a failure.

## Results

| Test | Result |
|---|---|
| 40 random real user reports (tool-call issues in vLLM and SGLang) | Cause and fix found for 8, verified on the users' own outputs (vs. 2 before `--output` and reasoning checks); 7 more covered but not verifiable here (no raw output posted, or a version older than 0.20); 10 are outside what a parser check can see (request handling, GPU-side corruption) |
| Reported bugs, replayed exactly | 15 of 15 fail on the affected versions (14 with the exact reported symptom) and pass on the versions that fixed them |
| The same bugs, found blind by the tool's own cases | 16 of 16, on the right versions |
| Issue-tracker corrections | 4 closed SGLang issues still reproduce on 0.5.23. 3 open vLLM issues are already fixed in 0.34.0 |
| Not yet reported (vLLM 0.34.0) | DeepSeek V3/V3.1 cut the text next to a tool call. Mistral v11+ puts trailing text into the arguments when streaming |

Details: [docs/VALIDATION.md](docs/VALIDATION.md), [validation/user_sample_scoring.md](validation/user_sample_scoring.md). Which parser works on which version: [docs/MATRIX.md](docs/MATRIX.md).

## Supported

- **Engines:** vLLM (tested on 0.20.2, 0.30.0 and 0.34.0) and SGLang (tested on 0.5.23).
- **Tool parsers:** `hermes`, `qwen3_coder`, `deepseek_v3`, `deepseek_v31`, `deepseek_v32`, `deepseek_v4`, `kimi_k2`, `glm45`, `glm47`, `minimax_m2`, `gemma4`, `mistral` (v11+ and pre-v11), `llama3_json`, `pythonic`, `jamba`, `internlm`.
- **Reasoning + tool pairs:** `qwen3+hermes`, `qwen3+qwen3_coder`, `deepseek_v3+deepseek_v31`, `glm45+glm45`, `glm47+glm47`.

Exit code 0 means everything passed, so it works as a CI gate before an engine upgrade.

License: Apache-2.0.
