# vllm-sglang-tool-call-parser-debugger

<p align="center"><img src="docs/poster.png" alt="vllm-sglang-tool-call-parser-debugger" width="720"></p>

<p align="center"><a href="https://doi.org/10.5281/zenodo.24673045"><img src="https://zenodo.org/badge/DOI/10.5281/zenodo.24673045.svg" alt="DOI"></a></p>

**Find why vLLM and SGLang tool-call parsers break your AI agent's tool calls, and what to fix.**

**For teams running agents on Qwen models served by vLLM: vllm-sglang-tool-call-parser-debugger tells you, in one command, why a tool call, its arguments or the thinking came back wrong, and what to change.** It runs your vLLM version's own serving code on your model's raw output, so no GPU is needed. Every 2026 vLLM issue of this kind that it can see is a test case on vLLM's real server ([the slice](validation/slice/SCORE.md)). It also covers 18 other tool-call formats and SGLang.

```bash
pip install vllm-sglang-tool-call-parser-debugger     # where vLLM or SGLang is installed
tcdebug demo            # see it diagnose a real bug report first
tcdebug --server http://localhost:8000 --request failing_request.json
```

It sends the failing request to your server as your client does (once; twice for a streamed request on SGLang), gets the model's raw output, and checks it. Here it is on vLLM 0.34.0's own server, replaying the model output from a real report ([vllm#48347](https://github.com/vllm-project/vllm/issues/48347); see `validation/live/`):

```text
$ tcdebug --server http://localhost:8000 --request request.json
tcdebug · vllm 0.34.0 · --tool-call-parser internlm · server vllm 0.34.0

  note: parser not given: checking --tool-call-parser internlm, the format this output is in. Pass --parser if your server uses another.

✗ Your server streamed a wrong result, and the internlm parser causes it: the call to `get_weather` is lost (1 written, 0 returned).

  The model wrote:          get_weather({"city": "Tokyo"}), text "Sure, let me check."
  Your server streamed:     text "Sure, let me check."  [wrong]
  Replay, your 3 deltas:    text "Sure, let me check."  [wrong] (3 of them carried several tokens)
  → The replay of your server's own deltas gives the same wrong result: the parser causes it, not the model or the client.
  Replay, no streaming:     get_weather({"city": "Tokyo"}), text "Sure, let me check."
  Replay, all 27 splits:    fails in 1/27 · trigger: `.<|action_start|><|plugin|>{"name": "get_weather", "parameters": {"city": "Tokyo"}}<|action_end|>`

What to do:
  • Workaround now: `"stream": false` for tool-calling requests (non-streaming returns the right result).
  • Or keep streaming with one token per delta: `--stream-interval 1`, no speculative decoding or MTP, no `--async-scheduling`.
  • Report it upstream with this report: it holds your output, the expected result and the minimal deltas.

Full report (ready to attach to an issue): tcdebug-report/vllm-0.34.0-internlm-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20internlm%20tool%20parser%3A%20the%20call%20to%20%60get_weather%60%20is%20lost%20%281%20written%2C%200%20returned%29%20when%20several%20tokens%20share%20a%20stream%20delta
```

## What it tells you

One verdict, with the fix:

- **You chose the wrong parser.** The output is in another model family's format; serve with `--tool-call-parser X`.
- **A start marker was stripped.** Send `"skip_special_tokens": false`.
- **The parser drops part of the output:** a call, a parameter or text.
- **Streaming changes the result.** You get the exact tokens that must share one delta to trigger it, and the workaround.
- **Quoted markup becomes a call.** An example the model wrote in a code fence comes back as a real tool call.
- **The arguments are broken:** invalid JSON, duplicate keys, a required parameter missing, or a tool that isn't in the request.
- **The server ignored the request:** `tool_choice` `required`, a named tool or `none` not honoured, `finish_reason` saying `tool_calls` with no call, or calls without ids (`--server` and `watch`).
- **The model wrote the call inside its thinking** and never closed it, so the reasoning parser keeps it.
- **Thinking and answer are mixed up** (add `--reasoning-parser`).
- **The request or template explains it:** the template switched thinking off but `enable_thinking` wasn't sent, `stop` strings break streamed thinking, `tool_choice` `required` after tool results or with several calls, `tool_choice: null`.
- **The model explains it:** it ended inside its thinking, was cut off by `max_tokens`, or wrote malformed markup (often speculative decoding).
- **The parser is fine.** Then look at the client (for example, one that reads `reasoning_content` while vLLM sends `reasoning`).

Every run also writes a markdown report, ready to attach to an upstream issue, and prints a link that opens the issue on the engine's tracker with a title filled in.

## Four ways to run it

**1. Against your running server:** `--server URL --request FILE`, where FILE is the chat request body your agent sent (`model`, `messages`, `tools`, `stream`; an OpenAI SDK `extra_body` is merged in). It reads the engine, the version and, on SGLang, the parser from the server, and shows what your server returned next to what the model wrote. If the request streams on vLLM, it also replays your server's own deltas. It replays with the engine installed where it runs, so run it next to the server's version (it warns on a mismatch). The simplest place is the server's container:

```bash
docker exec -i <container> sh -c 'pip install -q vllm-sglang-tool-call-parser-debugger && tcdebug --server http://localhost:8000 --request -' < failing_request.json
```

**2. Watch your agent:** `watch --server URL`. A proxy: point your agent at it instead of the server, and it checks every tool-calling response as it happens, without slowing the stream. Each wrong one gets a verdict and a report with its request and raw output, so you don't need to know which request failed. Your client gets the same responses. (SGLang sends no token ids while streaming, so there streamed responses get the request checks only.) Tested with the official `openai` client in front of vLLM's real server (`validation/live/WATCH.md`).

```bash
tcdebug watch --server http://localhost:8000 --port 8001    # then use http://localhost:8001/v1
```

**3. Offline, from the raw output:** `--output raw.txt` takes the model's text with special tokens kept. `--response resp.json --tokenizer <model>` takes a saved response to a request sent with `"return_token_ids": true`. The parser is detected from the output if you leave out `--parser`. To see it work first, `tcdebug demo` runs it on a real bug report's output that ships with the package.

**4. Before an engine upgrade:** `--parser NAME` or `--all`. This runs 12 test cases written in each model's real format through that version's parsers, once without streaming and under 27 ways of splitting the stream. Every failure is shrunk to the tokens that trigger it. Exit code 0 means everything passed, so it works as a CI gate:

```yaml
- run: pip install vllm==0.34.0 vllm-sglang-tool-call-parser-debugger    # the version you plan to deploy
- run: tcdebug --engine vllm --parser qwen3_coder
```

## Why

Agents break when the server mangles a tool call: a call is silently dropped, the arguments are not valid JSON, the thinking leaks into the answer, or the text is cut off. Across 61,576 issues in 10 serving projects, this is the fastest-growing user problem: 4 issues per half-year in early 2024, 292 in late 2026, 778 in total. Many of these bugs appear only when the server sends several tokens in one stream delta (speculative decoding, MTP, `stream_interval`, async scheduling). The engines' own tests rarely catch that, because they stream one token at a time.

## How it works

- **Your engine's own parser, along its own server path.** Each version is driven the way its server calls the parser, including end-of-stream flushes.
- **An independent reading of what the model meant.** A lenient reader per format says which calls and text the model wrote. It ignores markup inside code fences. The parser's answer is compared against it, without and with streaming.
- **Only cuts a real tokenizer can make.** Streams are split only at the model's own token boundaries, and each marker is kept or dropped on decode as the model's tokenizer does. So a finding is never an artifact of an impossible split.

Black-box checkers such as toolcall-conformance query a live server. They get whatever chunking the model happens to produce, and they can't say which tokens caused a failure.

## Results

| Test | Result |
|---|---|
| **Qwen on vLLM: every in-scope 2026 issue** (37 of 61; the rest are HTTP 400s, GPU generation, other models), on vLLM's real server and the reporter's version (0.13–0.34) | **36 of 37 solved and verified**, from 15 before this round; 1 partial (workaround found, exact symptom not reproduced) |
| **30 fresh real reports it had never seen** (blind, random) | Of the 19 in scope: 8 solved and verified (3 before the fixes this test drove), 9 covered but not verifiable here, 2 not covered |
| `--server` against vLLM's real server (scripted model), on 0.20.2, 0.30.0 and 0.34.0 | 39 of 39 runs right, reasoning included. In every run, the replay equals what the server returned or streamed |
| Real model outputs from 44 GitHub issues, on the reporters' versions | Verdict names the reported problem in 43; the miss feeds single characters that no tokenizer produces |
| The same real outputs through vLLM's real server (29 issues, 4 versions) | The replay equals what the server sent in 86 of 86 checks |
| 40 random real user reports (the set the first fixes were tuned on) | Cause and fix found for 9, verified on the users' own outputs (2 before `--output`); 7 covered but not verifiable; 10 outside what a parser check can see |
| Reported bugs, replayed exactly | 15 of 15 fail on the affected versions and pass on the versions that fixed them |
| The same bugs, found blind by the generic cases | 16 of 16, on the right versions |
| Tracker corrections | 4 closed SGLang issues still reproduce on 0.5.23. 3 open vLLM issues are already fixed in 0.34.0 |
| Not yet reported (vLLM 0.34.0) | DeepSeek V3/V3.1 cut the text next to a tool call. Mistral v11+ puts trailing text into the arguments when streaming |

Details: [docs/VALIDATION.md](docs/VALIDATION.md). Which parser works on which version: [docs/MATRIX.md](docs/MATRIX.md).

## Supported

- **Engines:** vLLM and SGLang. Tested on vLLM 0.13.0, 0.15.1, 0.16.0, 0.17.0, 0.18.1, 0.19.0, 0.20.2, 0.27.1, 0.30.0, 0.34.0 and SGLang 0.5.9, 0.5.17, 0.5.20, 0.5.23.
- **Tool parsers:** `hermes`, `qwen3_coder`, `qwen3_xml`, `qwen25`, `deepseek_v3`, `deepseek_v31`, `deepseek_v32`, `deepseek_v4`, `kimi_k2`, `glm45`, `glm47`, `minimax_m2`, `gemma4`, `mistral` (v11+ and pre-v11), `llama3_json`, `pythonic`, `olmo3`, `jamba`, `internlm`. SGLang names (`deepseekv31`, `minimax-m2`, …) work too. `tcdebug list` shows what your installed engine has.
- **Reasoning + tool pairs:** `qwen3+hermes`, `qwen3+qwen3_coder`, `deepseek_v3+deepseek_v31`, `glm45+glm45`, `glm47+glm47`.

A wrong or missing diagnosis is a bug: open an issue with the report attached.

License: Apache-2.0.
