# Drafts for Ameerul to post

Each draft is checked: run the matching command and you get the output shown.

---

## 1. New vLLM issue: DeepSeek V3/V3.1 streaming drops the last token of text before a tool call

**Title:** [Bug]: DeepSeek V3/V3.1 tool parsers drop the text token that shares a stream delta with the tool-call start tokens

**Body:**

With `--tool-call-parser deepseek_v31` (or `deepseek_v3`) and streaming, text written just before a tool call loses its last token. This happens when that token arrives in the same delta as `<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>`, which is common with several tokens per delta (MTP, `stream_interval > 1`, async scheduling). Non-streaming keeps the text.

The model writes `Let me check.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather…`. Streamed content is `Let me check`. Non-streaming content is `Let me check.`.

Reproduction, with no GPU and no model download: `docs/upstream/repro_vllm_deepseek_text.py` (attached).

Cause: in `extract_tool_calls_streaming`, the "starting a new tool call" branch sets `text_portion = None` when `len(delta_token_ids) > 1`, so the text before `<｜tool▁calls▁begin｜>` in that delta is discarded. The V3 parser also drops the first token of text written after the calls when it shares a delta with `<｜tool▁call▁end｜><｜tool▁calls▁end｜>`.

Same bug class, already open in SGLang: sgl-project/sglang#42136. Related, in the same parsers: #48020, #48342.

Tested on v0.34.0, v0.30.0 and v0.20.2, also through vLLM's own OpenAI server with a scripted engine that emits ` for you.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>` in one step: the client receives `Let me check that` instead of `Let me check that for you.` (vllm-sglang-tool-call-parser-debugger `validation/live/`, scenario "new: DeepSeek V3.1 text end and call start in one step").

Found with vllm-sglang-tool-call-parser-debugger, which runs vLLM's parsers under every stream split and shrinks each failure to the tokens that trigger it.

---

## 2. Comment on vllm#48975: the streaming path is still affected

> On v0.34.0 the non-streaming path is fixed, but streaming still puts the trailing text into `arguments`, at any delta size, including one token per delta. Model output `[TOOL_CALLS]get_weather[ARGS]{"city": "Paris", "unit": "celsius"}\nI will report back once it returns.` streams arguments `{"city": "Paris", "unit": "celsius"}\nI will report back once it returns.`. It also reproduces through vLLM 0.34.0's own OpenAI server with a scripted engine, one token per step: the client receives arguments `{"city": "Paris"}\nI will report back.` and no content. Reproduce with `tcdebug --engine vllm --parser mistral`.

---

## 3. Comments on closed SGLang issues that still reproduce on 0.5.23

Post on each, and ask a maintainer to reopen:

> This still reproduces on sglang 0.5.23 with the reproduction above (identical output). The issue was closed as inactive, not fixed.

- sgl-project/sglang#27910: pythonic drops every call when an argument is negative.
- sgl-project/sglang#41316: Gemma 4 returns `null` and exponent numbers as strings.
- sgl-project/sglang#33901: GLM-4.7 loses the second of two calls in the final increment.
- sgl-project/sglang#25073: Gemma 4's streamed call index is the tool's position in `tools`. In vllm-sglang-tool-call-parser-debugger's `bool-null` case, the only call gets index 6.

---

## 4. Comments on open vLLM issues that are fixed in 0.34.0

> The reproduction in this issue no longer fails on v0.34.0. It still failed on v0.30.0 [or v0.20.2]. It can probably be closed.

- vllm-project/vllm#48294: llama3_json, whole message in one delta. Fails on 0.20.2 and 0.30.0; passes on 0.34.0.
- vllm-project/vllm#45439: qwen3_coder, whole call in one delta. Fails on 0.20.2; passes on 0.30.0 and 0.34.0.
- vllm-project/vllm#48318: Mistral v11, content plus two calls in one delta. Fails on 0.20.2; passes on 0.30.0 and 0.34.0.
