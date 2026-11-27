# The slice: Qwen-format tool calling on vLLM

**Who:** teams running agents on Qwen models served by vLLM (Qwen2.5, Qwen3, Qwen3.5–3.8, Qwen3-Coder, Qwen3-VL, and other models using the same formats), with `--tool-call-parser hermes`, `qwen3_coder`, `qwen3_xml` or `qwen25`, with or without `--reasoning-parser qwen3`.

**Why this slice:** Qwen is the largest model family in the 778 tool-call issues from the 61,576-issue study: 132 issues (97 on vLLM, 35 on SGLang), growing 7 → 22 → 14 → 43 → 46 per half-year. This triage covers the vLLM issues from 2026, the current releases (0.13 onward). The 36 from 2024–2025 were filed on vLLM 0.6–0.11, which teams no longer run.

**The job:** the agent's tool call, arguments, thinking or text came back wrong. Say why, and what to change.

**In scope:** what the server returned is wrong, or the request's tool-call contract is broken: the parser, the reasoning parser, request handling (`tool_choice`, `stop`, `chat_template_kwargs`, `finish_reason`), or the model's own output (malformed, unfinished, cut off).
**Out of scope:** the server rejects the request before generating (HTTP 400), crashes under load, corrupts generation on the GPU, or the problem is in the chat template's prompt, logprobs or the Responses API.

## All 61 vLLM issues from 2026

| Issue | What the reporter saw | Triage | Case |
|---|---|---|---|
| vllm#31871 | streaming returns raw `<tool_call>` text (hermes, Qwen3-VL) | in scope | slice |
| vllm#32152 | final `}` dropped while streaming with MTP (hermes) | in scope | slice |
| vllm#32638 | two calls: arguments merged, next request fails (hermes) | in scope | slice |
| vllm#34322 | streaming crash, IndexError in the end-of-stream flush (qwen3_coder) | in scope | slice |
| vllm#34406 | arguments hold parameters the description says not to send | in scope | slice |
| vllm#35221 | output cut inside the thinking returned as content | in scope | slice |
| vllm#35266 | streamed arguments miss their opening `{` (qwen3_coder) | in scope | slice |
| vllm#35800 | MTP: calls with name null, arguments `{}` (qwen3_xml + qwen3) | in scope | slice |
| vllm#36233 | `required` after tool results still returns calls | in scope | slice |
| vllm#36769 | "Error in extracting tool call", ValueError (qwen3_coder) | in scope | slice |
| vllm#37558 | Spring AI shows empty reasoningContent | in scope | slice |
| vllm#38106 | `required` + MTP: no calls, finish_reason tool_calls | in scope | slice |
| vllm#38789 | streaming with `stop` leaks `</think>` into content | in scope | slice |
| vllm#39771 | no call returned for a valid call | in scope | real corpus |
| vllm#43220 | thinking cut when `</think><tool_call>` share a delta | in scope | slice |
| vllm#43221 | thinking truncated when `</think>` and `<tool_call>` share a delta | in scope | slice |
| vllm#43238 | array argument with true/null comes back as a string (qwen3_xml) | in scope | slice |
| vllm#43713 | 2 calls, 1 returned with invalid JSON | in scope | real corpus |
| vllm#45167 | no call returned (qwen3_coder) | in scope | real corpus |
| vllm#45440 | second call dropped when it shares a delta with the first's end | in scope | reported bugs |
| vllm#47137 | cut by max_tokens inside `<tool_call>`: stream and batch disagree | in scope | slice |
| vllm#53284 | template closes thinking, whole answer returned as reasoning | in scope | slice |
| vllm#54808 | qwen3_coder ignores `required` and named tool_choice | in scope | slice |
| vllm#55420 | model ends inside `<think>`: empty content | in scope | slice |
| vllm#55552 | `required` not enforced when streaming | in scope | slice |
| vllm#56077 | ngram speculative decoding: mangled names and arguments | in scope | slice |
| vllm#57699 | parameter `body` missing | in scope | real corpus |
| vllm#58147 | extra call `function_name` | in scope | real corpus |
| vllm#59218 | text lost without streaming | in scope | real corpus |
| vllm#60769 | `required` with the hermes grammar: 1 call instead of 2 | in scope | slice |
| vllm#61206 | `</think>` inside an argument | in scope | real corpus + live |
| vllm#63309 | text after a stray `<tool_call>` lost while streaming | in scope | real corpus |
| vllm#63346 | `tool_choice: null`: batch drops calls, stream keeps them | in scope | slice |
| vllm#63358 | valid call lost | in scope | real corpus |
| vllm#65242 | streamed arguments not valid JSON | in scope | real corpus |
| vllm#67157 | output in hermes format, served with qwen3_xml | in scope | real corpus |
| vllm#69190 | stray `<|im_start|>` inside the call | in scope | real corpus |
| vllm#34932 | 1% HTTP 500 under concurrency (tokenizer "Already borrowed") | out: crash under load | |
| vllm#36794 | `required` + max length → HTTP 400 | out: HTTP 400 | |
| vllm#37737 | `<tool_call>` missing from streamed logprobs | out: logprobs | |
| vllm#38603 | last chunk holds empty-string tool_calls | out: added by a gateway (its usage fields are not vLLM's) | |
| vllm#40528 | (fresh sample) | out: see validation/fresh | |
| vllm#46249 | Responses API with MTP | out: Responses API | |
| vllm#55495 | arguments cut, `</parameter` leaks (via `/v1/responses`) | out: Responses API | |
| vllm#47194 | prefix caching + MTP corrupt generation on hybrid models | out: GPU generation | |
| vllm#49216 | API feature | out: see validation/real | |
| vllm#52741 | `strict` rendered into the prompt | out: chat template | |
| vllm#54491 | `--chat-template-content-format openai` → HTTP 400 | out: HTTP 400 | |
| vllm#55152 | guidance backend rejects structural tags → HTTP 400 | out: HTTP 400 | |
| vllm#55754 | forced calls without `--enable-auto-tool-choice` → HTTP 400 | out: HTTP 400 | |
| vllm#63130 | Rust frontend rejects `reasoning` + `reasoning_content` → HTTP 400 | out: HTTP 400 | |
| vllm#38837 | Gemma 4 parser init | not the slice | |
| vllm#38855 | Gemma 4 reasoning parser | not the slice | |
| vllm#43728 | Kimi K2 `thinking` vs `enable_thinking` | not the slice | |
| vllm#46940 | gpt-oss Responses API | not the slice | |
| vllm#61632 | Olmo 3 | not the slice | |
| vllm#65934 | Olmo 3 | not the slice | |
| vllm#66173 | pythonic | not the slice | |
| vllm#66180 | xLAM | not the slice | |
| vllm#69161 | Olmo 3 | not the slice | |
| vllm#69331 | pythonic | not the slice | |

**37 in scope, 14 out of scope, 10 not this slice.**
