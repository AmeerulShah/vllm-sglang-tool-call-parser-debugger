# Fresh blind sample: 30 real reports the tool had never seen

**Why:** the first 40-report sample was also what drove the product changes, so its score could flatter the tool. This sample was drawn at random (seed 2026) from the 384 vLLM and SGLang tool-call issues in the 61,576-issue study that were not used before. I read each one and labelled its real cause, then ran the tool the way that user would: `--output` on the output the issue quotes, or rebuilt in the model's format when the issue describes it exactly; for request problems, `--server` against vLLM's real server (`validation/live/realserver.py`). Cases: `cases.py`; tool output: `results.jsonl`.

## Result

| Status | Before this round | After | Issues |
|---|---:|---:|---|
| **Solved end to end, verified:** the verdict names the reported problem | 3 | **8** | sglang#14433, sglang#16371, sglang#31912, vllm#36654, vllm#43220, vllm#53255 (reproduced exactly on vLLM 0.27.1's real server), vllm#54808, vllm#65934 |
| Covered, not verifiable here: no output posted, or a version older than 0.20 | 5 | 9 | sglang#12253, sglang#23071, vllm#7827, vllm#21301, vllm#21565, vllm#35221, vllm#37277, vllm#55495, vllm#63346 |
| Not covered | 11 | 2 | sglang#17873 (Kimi K2.5 reasoning parser), vllm#60769 (`required` grammar drops parallel calls) |
| Outside what this tool can see: engine crash, GPU numerics, chat-template rendering, Responses API, CI, server errors | 11 | 11 | sglang#7304, sglang#8580, sglang#10383, sglang#33163, sglang#42961, vllm#9312, vllm#19545, vllm#23098, vllm#24509, vllm#40528, vllm#43244 |

In scope (19 of 30): **8 solved and verified (42%), 9 covered, 2 not covered.** Before this round: 3 solved, 11 not covered.

## What the blind test caught, and what changed

| Gap found | Reports | Fix |
|---|---|---|
| A tool call written inside unfinished thinking got a wrong diagnosis | sglang#14433, vllm#36654 | New verdict: the model wrote the call inside its thinking and never closed it, so the reasoning parser keeps it; the cause is the model or template |
| Output cut off inside the thinking with the template opening `<think>` was not expected as reasoning | vllm#35221 | Expected result treats unfinished thinking as reasoning |
| Requests where `tool_choice` was ignored were blamed on the model ("try `required`") | vllm#53255, vllm#54808, vllm#63346, vllm#21565, vllm#7827 | `--server` and `watch` check the request's contract: `required` must return a call, a named tool must be the one called, `none` must return none, forced arguments must be valid JSON, and `finish_reason: "tool_calls"` needs a call |
| Streamed calls with empty arguments passed | vllm#21301 | Flagged: empty arguments are not `{}` and clients can't parse them |
| Olmo 3 format missing | vllm#65934 | Added `olmo3`; the 0.20.2 negative-number bug it found reproduces on vLLM's real server |
| SGLang 0.5.9 reasoning parsers crashed the tool; requests with no tools and reasoning parsers without `<think>` in the output crashed it | sglang#14433, vllm#35221, vllm#36654 | Driver fixes |
| A hang was reported as a crash | sglang#31912 | Says it hangs, and that a stuck worker blocks other requests |

"Rebuilt" outputs (sglang#16371, sglang#23071, vllm#36654, vllm#43220, vllm#55495) follow the issue's description in the model's real format; two of them (sglang#23071, vllm#55495) did not reproduce, so they count as not verifiable rather than solved.
