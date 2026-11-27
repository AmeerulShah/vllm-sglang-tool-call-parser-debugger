# Changelog

## 0.1.0 (unreleased)

- `--server URL --request FILE`: sends the failing request to your running vLLM or SGLang server once, gets the raw output (decoded on the server, special tokens kept), and checks it. It shows what the server returned next to what the model wrote. When the request streams on vLLM, it also replays the parser with the server's own delta boundaries.
- `--output FILE` / `--response FILE`: the same check offline, from the raw output or a saved response.
- `watch --server URL`: a pass-through proxy in front of the server that checks every tool-calling response as the agent runs, and saves a report for each wrong one.
- Reports are written for maintainers: raw output, expected result, what the server returned or streamed, replays, and the command to rerun. A link opens the upstream issue with a title filled in.
- A plain-text answer to a tool request is called out as a prompt, template or model issue, not a parser one.
- Request contract checks in `--server` and `watch`: `tool_choice` `required`, named and `none` honoured, forced arguments valid JSON, `finish_reason: "tool_calls"` only with a call.
- New verdict for a tool call written inside thinking that never ends; empty streamed arguments flagged; hangs reported as hangs.
- `olmo3` format.
- `toolcall-check demo`, a start guide when run with no arguments, progress lines, and plain errors for missing or invalid files.
- Verdicts: wrong parser, stripped start marker, a call or text the parser drops, quoted markup turned into a call, stray special tokens, invalid or duplicate-key JSON, reasoning mixed into the answer, and streaming results that differ, with the minimal trigger and a workaround.
- `--parser NAME` / `--all`: checks an engine version's parsers with 12 generic cases (7 for reasoning pairs), without streaming and under 27 stream splits, cut only at real tokenizer boundaries.
- Engines: each version's own serving path, tested on vLLM 0.20.2, 0.27.1, 0.30.0, 0.34.0 and SGLang 0.5.9, 0.5.17, 0.5.20, 0.5.23. 19 tool-call formats, 5 reasoning pairs.
