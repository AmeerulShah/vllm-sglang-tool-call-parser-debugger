# Real user reports vs. toolcall-check (baseline, before improvements)

**Sample:** 40 issues, random (seed 7), from the 451 vLLM and SGLang issues among the 778 tool-call-parsing issues. Each one was read and labelled with its actual cause. The question for each: if this user ran toolcall-check, would it reproduce their symptom, explain the cause, and give a fix?

| Cause (what was really wrong) | Reports | Issues | Does toolcall-check v0.1 solve it end to end? |
|---|---:|---|---|
| Parser mis-parses valid output, supported format | 2 | vllm#59218, vllm#48294 | Reproduces and names the trigger; gives no fix advice |
| Parser mis-parses valid output, format not supported | 5 | vllm#32352 (Seed-OSS), vllm#47986 (DeepSeek V4 DSML), vllm#60348 (InternLM2), vllm#69213 (Jamba), sglang#44941 (DeepSeek V3.2/V4 DSML) | No: format missing |
| Reasoning parser splits thinking and answer wrongly | 7 | vllm#14761, vllm#13125, vllm#17655, vllm#34625, sglang#37652, vllm#14170, vllm#61206 | No: reasoning parsers not tested |
| Model output malformed or unusual (missing closing tag, truncated, marker quoted in prose, extra JSON) | 6 | vllm#39771, vllm#57699, vllm#62051, vllm#17790, vllm#69243, vllm#21303 | No: only well-formed output is tested; the user can't check their own output |
| Wrong parser chosen, or parser doesn't match the model's template | 4 | vllm#17161 (llama3_json used for Qwen), sglang#37608 (auto picked glm45), vllm#16190 (Mistral 3.1 with a JSON template), vllm#16341 | No: the tool can't take the user's output and say which parser fits |
| Model output differs from what the parser expects | 1 | vllm#17089 | No (same reason) |
| Streaming fields missing (`id` or `type` on later calls) | 3 | sglang#7048, vllm#18412, vllm#16340 | No: these fields aren't checked |
| gpt-oss (Harmony format) | 2 | vllm#26083, vllm#22578 | No: format missing |
| API features: `tool_choice`, Responses API | 5 | vllm#55080, vllm#49216, vllm#33215, vllm#62639, vllm#33017 | Out of scope: request handling, not parsing |
| Engine corrupts generation (pipeline parallelism, prefix cache, speculative decoding with structured output) | 4 | vllm#46262, vllm#46263, vllm#59926, vllm#44006 | Out of scope: needs a GPU and the model |
| Not a tool-call issue | 1 | vllm#14887 | — |

**Baseline: 2 of 39 real reports solved end to end (5%), and those 2 without fix advice.**

The tool catches the bug class it targets, but real users mostly arrive with a symptom and their own model output. Their main causes are reasoning parsers, wrong parser choice, unusual output and missing formats. About 9 of 39 (23%) are outside what a parser checker can see.

## What this asks the product to do, ranked by the number of reports it unlocks

1. **Check the user's own output** (11: malformed or unusual output, wrong parser, model deviation). Paste the raw output; the tool replays it through every split and through every parser, and says whether the parser is at fault, the output is malformed, or a different parser fits.
2. **Reasoning parsers** (7). Test where thinking ends and the answer and tool calls begin, under every split.
3. **Missing formats** (7). DeepSeek V3.2/V4 DSML, Seed-OSS, InternLM2, Jamba, gpt-oss Harmony.
4. **Streaming fields** (3). `id` and `type` on the first delta of every call, indexes 0..n-1.
5. **Fix advice** in every report: a workaround such as `--stream-interval 1`, turning off speculative decoding, or `stream=false`, plus the version that fixes it when one is known.
