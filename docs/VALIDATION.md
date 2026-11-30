# Validation: does vllm-sglang-tool-call-parser-debugger catch the bugs users actually hit?

Seven tests, all reproducible with the commands at the end. The raw output is in `results/` and `validation/`.

## The slice: Qwen-format tool calling on vLLM

All 61 vLLM issues from 2026 about Qwen-format tool calls (hermes, qwen3_coder, qwen3_xml, qwen25, qwen3 reasoning) were triaged: 37 are in scope, 14 out of scope (HTTP 400 before generation, crashes under load, GPU generation, chat-template prompts, logprobs, Responses API), 10 about other models ([TRIAGE.md](../validation/slice/TRIAGE.md)). Each in-scope issue runs on vLLM's real server, on the reporter's version, with a scripted model writing the reported output in the reported delta sizes; `tcdebug --server` then runs as the reporter would.

**36 of 37 solved and verified (97%)**, from 15 before this round; 47 of 47 case-version runs name the reported problem. The one partial is vllm#35800: the reporter's exact symptom does not reproduce on the rebuilt output, but the tool finds a streaming bug in the same place and gives the reporter's own fix. Details: [SCORE.md](../validation/slice/SCORE.md).

## 0. Real users: does it take someone from symptom to fix?

I took 40 random tool-call issues from vLLM and SGLang, read each one, and labelled its real cause. Then I ran the tool the way that user would.

**Before:** the first version solved 2 of 39 end to end. Most users arrive with a symptom and their own output, and the real causes were things that version didn't check: reasoning parsers, the wrong parser choice, unusual output, missing formats.

**What I built in response:**
- `--output` and `--response`: check the user's own output.
- Reasoning + tool parser pairs.
- `id` and `type` checks on streamed calls.
- Fix advice in every report.
- Three more formats: DeepSeek V3.2/V4 DSML, Jamba, InternLM2.

**After:**

| Status | Reports |
|---|---:|
| Cause and fix found, verified on the user's own output or exact scenario | 8 |
| Covered, but not verifiable here (no raw output posted, or a version older than 0.20) | 7 |
| Outside what a parser check can see (request handling, GPU-side corruption) | 10 |
| Not yet covered (gpt-oss Harmony, Seed-OSS and other formats, named `tool_choice`, …) | 14 |

Per-issue table and examples: [validation/user_sample_scoring.md](../validation/user_sample_scoring.md). The users' outputs are in `validation/user_outputs/`.

## 0b. A fresh blind sample: 30 reports the tool had never seen

Section 0's 40 reports drove the first fixes, so its score could flatter the tool. A second sample of 30 was drawn at random (seed 2026) from the 384 vLLM and SGLang tool-call issues not used anywhere before, and scored the same way. Of the 19 in scope, the tool solved 3 at first. The misses drove this round of fixes: a verdict for tool calls written inside unfinished thinking, request contract checks in `--server` and `watch`, empty streamed arguments, the Olmo 3 format, and three driver crashes. After them it solves **8 of 19, each verified**, for example vllm#53255 reproduced exactly on vLLM 0.27.1's real server. 9 more are covered but not verifiable here, and 2 are not covered. Details: [validation/fresh/SCORE.md](../validation/fresh/SCORE.md).

## 1. Real model outputs: 44 issues that post the model's exact output

`validation/real/corpus.py` holds 44 tool-call issues from vLLM and SGLang that post the model's exact raw output, with the reporter's parser, tools and reasoning settings. `tcdebug --output` ran on each, on the reporter's engine version or the nearest one available, and on a version with the fix where there is one (60 runs on vLLM 0.20.2, 0.27.1, 0.30.0, 0.34.0 and SGLang 0.5.9, 0.5.17, 0.5.20, 0.5.23). I read each issue and graded whether the verdict names the reported problem.

**43 of 44 pass.** The verdicts include the wrong parser (vllm#17161, sglang#26790), a stripped start marker (vllm#16190), a dropped parameter (vllm#57699), quoted markup turned into a call (vllm#57541), a stray special token inside a call (vllm#69190), duplicate JSON keys (sglang#52878) and calls lost only when several tokens share a delta (vllm#48347, sglang#37634). The miss, sglang#35564, feeds single characters, splitting inside words, which no tokenizer does; vllm-sglang-tool-call-parser-debugger only cuts where a tokenizer can. Per-issue verdicts: [validation/real/SCORE.md](../validation/real/SCORE.md).

## 2. `--server` against vLLM's real server

`validation/live/realserver.py` starts vLLM's own OpenAI server (chat route, chat template, parser, stream processor, `/detokenize`, `/version`) with the model replaced by a scripted engine that emits chosen tokens in chosen groups per step. `tcdebug --server` then runs against it as a user would.

**13 of 13 scenarios give the expected verdict on each of vLLM 0.34.0, 0.30.0 and 0.20.2** (three different streaming code paths, 39 runs): correct calls (without streaming, and streamed four tokens per step), text lost after a call, invalid streamed arguments (vllm#65242, vllm#65774), streamed text cut at a stray marker (vllm#63309), calls or text lost only in multi-token steps (vllm#48347, vllm#48020, and the new DeepSeek text bug), and the qwen3 reasoning parser with thinking (quoted markup inside the thinking becomes a call, vllm#58147; on 0.20.2 the thinking loses its last token when it shares a step with `</think>`). In all 39 runs, vllm-sglang-tool-call-parser-debugger's replay gave exactly what the server returned or streamed, including a failure that differs by version (on 0.20.2, vllm#65774 streams duplicate keys instead of invalid JSON). When the same DeepSeek output streamed one token per step, the server got it right, and the tool said so and flagged the multi-token risk. Transcripts: [validation/live/](../validation/live/); `validation/live/check.py` grades them. The test also found a bug in vllm-sglang-tool-call-parser-debugger itself: on vLLM 0.2x it skipped the reasoning parser without streaming. It is fixed. The `watch` proxy was tested the same way, with the official `openai` client as the agent ([WATCH.md](../validation/live/WATCH.md)).

**The real-output corpus through the same real server:** every vLLM entry of section 1 (29 issues), on each version it lists, served from the reported output 3 tokens per step and checked without and with streaming. The replay equals what the server sent in **86 of 86** checks ([CORPUS-LIVE.md](../validation/live/CORPUS-LIVE.md)). The first pass found two gaps, both fixed: clients concatenate streamed tool names, as the `openai` SDK does, so `--server` now does too; and the stand-in engine has to hold back incomplete UTF-8, as vLLM's detokenizer does.

The SGLang path (`response_token_ids`, `/model_info` for the parser, `/detokenize` with `skip_special_tokens: false`) is tested against a stand-in server that follows SGLang 0.5.23's source (`tests/test_server.py`).

## 3. Exact replays: the reporters' own inputs give the reporters' own symptoms

`validation/reported.py` feeds each issue's model output and stream deltas, copied from its reproduction, through vllm-sglang-tool-call-parser-debugger's drivers. A bug should reproduce on the versions it affected and pass on the versions that fixed it.

| Issue | Reported problem | vLLM 0.20.2 (May) | 0.30.0 (Sep) | 0.34.0 (Nov) |
|---|---|---|---|---|
| [vllm#45439](https://github.com/vllm-project/vllm/issues/45439) | qwen3_coder: whole call in one delta, no tool call | reproduces | fixed | fixed |
| [vllm#45440](https://github.com/vllm-project/vllm/issues/45440) | qwen3_coder: second call dropped when it shares a delta with the first call's closing tag | reproduces | fixed | fixed |
| [vllm#45256](https://github.com/vllm-project/vllm/issues/45256) | qwen3_coder: closing tags in one delta (`stream_interval 8`), arguments incomplete | reproduces | fixed | fixed |
| [vllm#48294](https://github.com/vllm-project/vllm/issues/48294) | llama3_json: whole message in one delta, no tool call | reproduces | reproduces | fixed |
| [vllm#48020](https://github.com/vllm-project/vllm/issues/48020) | DeepSeek V3.1: start and end tokens in one delta, call dropped | reproduces | reproduces | reproduces |
| [vllm#48342](https://github.com/vllm-project/vllm/issues/48342) | DeepSeek V3: argument tail shares the end token's delta, gives `{"code": 1` | reproduces | reproduces | reproduces |
| [vllm#48975](https://github.com/vllm-project/vllm/issues/48975) | Mistral v11: text after the call lands inside the arguments | reproduces | fixed | fixed |
| [vllm#48318](https://github.com/vllm-project/vllm/issues/48318) | Mistral v11: content plus two calls in one delta | fails differently: the server crashes before the calls can merge | fixed | fixed |
| [vllm#47906](https://github.com/vllm-project/vllm/issues/47906) | Gemma 4: bare numbers and booleans returned as strings ("since v0.24.0") | correct (pre-0.24) | reproduces | reproduces |

| Issue | Reported problem | SGLang 0.5.23 | Tracker |
|---|---|---|---|
| [sglang#27910](https://github.com/sgl-project/sglang/issues/27910) | pythonic: a negative number drops every call | reproduces | closed by stale bot |
| [sglang#41316](https://github.com/sgl-project/sglang/issues/41316) | Gemma 4: `null` and `1e-05` returned as strings | reproduces, output identical to the report | closed by stale bot |
| [sglang#33901](https://github.com/sgl-project/sglang/issues/33901) | GLM-4.7: two calls in the final increment, second lost | reproduces | closed by stale bot |
| [sglang#42136](https://github.com/sgl-project/sglang/issues/42136) | DeepSeek V3.1: text that shares a delta with the call start is dropped | reproduces | open |
| [sglang#42373](https://github.com/sgl-project/sglang/issues/42373) | DeepSeek V3.1: whole call in one delta, arguments lost | reproduces | open |
| [sglang#42327](https://github.com/sgl-project/sglang/issues/42327) | DeepSeek V3: closing fence and end tokens in one delta, arguments `{}` | reproduces | open |

15 of 15 fail where they should (14 with the reported symptom; #48318 crashes first on 0.20.2), and the vLLM fixes show up in the right release. Where the report prints its output, vllm-sglang-tool-call-parser-debugger's output is identical: `{"n": "5", "x": "22.8", "b": "true", "arr": ["1", "2.5"]}` for #47906, and `{"exact": true, "limit": "null", "tolerance": "1e-05", …}` for #41316. So the drivers call the parsers the way the servers do.

## 4. Blind detection: vllm-sglang-tool-call-parser-debugger's own cases find the same bugs without being told

`tcdebug --all` uses 12 generic cases (one call, text before and after, two and three calls, nested arguments, negatives and floats, unicode, empty arguments, false/null/[], braces in prose, no call). It never sees the issues. On each version it flagged every bug above that the version had, and passed the ones that version had fixed:

| Bug | Version(s) | What vllm-sglang-tool-call-parser-debugger reported (trigger = the tokens that must share one delta) |
|---|---|---|
| vllm#45439 | 0.20.2 | qwen3_coder: tool call dropped, trigger `<tool_call>…</tool_call>` |
| vllm#45440 | 0.20.2 | qwen3_coder: second call lost, trigger `</tool_call>…<tool_call>…` |
| vllm#45256 | 0.20.2 | qwen3_coder: arguments not valid JSON, trigger `…</tool_call>` |
| vllm#48294 | 0.20.2, 0.30.0; passes 0.34.0 | llama3_json: tool call dropped when the message shares one delta |
| vllm#48020 | all three | DeepSeek: tool call dropped, trigger `<｜tool▁sep｜>…<｜tool▁call▁end｜>` |
| vllm#48342 | all three | DeepSeek: arguments not valid JSON, trigger `…<｜tool▁call▁end｜>` |
| vllm#48975 | 0.20.2 | Mistral: arguments not valid JSON without streaming (text after the call) |
| vllm#48318 | 0.20.2 | Mistral: crash while streaming (as in the replay) |
| vllm#47906 | 0.30.0, 0.34.0; not 0.20.2 | Gemma 4: nested `true`/`5`/`30` returned as strings |
| sglang#27910 | 0.5.23 | pythonic: case `negative-and-float` returns no call |
| sglang#41316 | 0.5.23 | Gemma 4: `null` returned as `"null"` |
| sglang#33901 | 0.5.23 | GLM-4.7: second call dropped, trigger `</tool_call><tool_call>…` |
| sglang#42136 | 0.5.23 | DeepSeek V3.1: last character of the text lost, trigger `…<｜tool▁calls▁begin｜>` |
| sglang#42373 | 0.5.23 | DeepSeek V3.1: arguments `{}`, trigger `<｜tool▁sep｜>…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` |
| sglang#42327 | 0.5.23 | DeepSeek V3: arguments `{}`, trigger `…<｜tool▁call▁end｜><｜tool▁calls▁end｜>` |
| sglang#25073 | 0.5.23 | Gemma 4: streamed call index is the tool's position in `tools` (6), not 0 |

16 of 16.

## 5. New findings and tracker corrections (for maintainers)

Not yet reported, on current releases:

1. **vLLM 0.34.0, DeepSeek V3 and V3.1:** the text the model writes just before a tool call loses its last token when that token shares a delta with `<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>`. `"…for you."` arrives as `"…for you"`. The cause: when a new call starts in a multi-token delta, the "starting a new tool call" branch sets `text_portion = None` (`deepseekv3_tool_parser.py`). The same bug is open in SGLang as #42136. The V3 parser likewise drops the first token of text written after the calls, trigger `<｜tool▁call▁end｜><｜tool▁calls▁end｜>\nI`.
2. **vLLM 0.34.0, Mistral v11+:** #48975 was fixed only without streaming. With streaming, at any split, text after the call still lands in `arguments`: `{"city": "Paris", "unit": "celsius"}\nI will report back…`.

Both reproduce through vLLM 0.34.0's own OpenAI server too (section 2, and a one-token-per-step Mistral run).

Tracker state that no longer matches the code:

- **Closed but still broken in SGLang 0.5.23:** #27910, #41316 and #33901 were closed by the stale bot with no fix, and #25073 is closed too. All four still reproduce.
- **Open but already fixed in vLLM 0.34.0:** #45439, #48294 and #48318 pass both the exact replay and the blind run, so they can be closed.

## Why the results are trustworthy

- **Real parser code, real server path.** vllm-sglang-tool-call-parser-debugger imports the engine's own parsers and follows that version's serving code:
  - vLLM 0.31 and later: `ChatStreamProcessor`.
  - vLLM 0.2x to 0.30: `parse_delta(..., finished=)`.
  - Earlier vLLM: `parse_delta` plus the server's end-of-stream argument flush.
  - SGLang: `parse_stream_chunk`, then `parse_stream_end`, then `_check_for_unstreamed_tool_args`.
- **Only cuts a real tokenizer can make.**
  - Text is cut at the model's own pre-tokenizer boundaries: the Qwen, Llama 3 and DeepSeek V3 patterns, copied from their `tokenizer.json`. Mistral uses its real tokenizer, bundled with `mistral-common`. Byte-level BPE never merges across a pre-token boundary, so every delta boundary vllm-sglang-tool-call-parser-debugger uses also exists in the real tokenizer.
  - This mattered once. An early version cut `":` into `"` and `:`, which no Mistral tokenizer does, and reported a Mistral bug that real token boundaries do not produce. Real boundaries removed it.
- **Special tokens behave as in the model.** Each marker is skipped or kept on decode according to the model's `tokenizer_config.json`:
  - Qwen3, DeepSeek V3, GLM-4.5, Kimi K2 and MiniMax-M2 tool markers are `"special": false`, so they stay in the text.
  - Llama 3.1's `<|python_tag|>` is special, so it is skipped on decode.
- **Unambiguous expectations.**
  - A case is skipped for formats that cannot express it: pythonic and `llama3_json` cannot carry text around a call.
  - `null` is tested on an integer-or-null parameter, because in formats that write strings raw, a string-or-null `null` is ambiguous.
  - Formats disagree on text after the last call, so each parser is held to its own non-streaming answer for it.

## Reproduce

```bash
# no GPU needed; vLLM's Python dependencies must be installed (or point PYTHONPATH at unpacked sources)
PYTHONPATH=<vllm-src>:. python -m vllm_sglang_tool_call_parser_debugger.cli --engine vllm --all --out results/vllm-X
python validation/real/run.py && python validation/real/score.py        # real outputs (section 1)
VLLM_SRC=<vllm-src> python validation/live/scenarios.py                  # real server (section 2)
PYTHONPATH=<vllm-src>:. python validation/reported.py
TOOLCHECK_ENGINE=sglang PYTHONPATH=<sglang-src>:. python validation/reported.py
python validation/matrix.py
```
