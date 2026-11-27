# `watch` between the OpenAI SDK and vLLM 0.34.0's real server

The agent is the official `openai` Python client with its `base_url` pointed at the proxy. The server is vLLM's own OpenAI server with a scripted engine (`realserver.py`) that writes the vllm#48347 output in three engine steps. The client sends the same request twice, without and with streaming. Reproduce: `VLLM_SRC=<vllm sources> python validation/live/watch_demo.py`.

```text
agent, non-streaming: Sure, let me check. ['get_weather'] | token_ids leaked to client: False
agent, streaming:     Sure, let me check. []

--- proxy terminal ---
toolcall-check watch · vllm 0.34.0 at http://127.0.0.1:8061 · parser internlm
Point your agent at http://127.0.0.1:8062/v1 . Reports go to <work>/reports. Ctrl-C to stop.

! #1 your client got it right, but the parser is fragile on this output: With streaming when several tokens share a delta, it gets it wrong: 1 tool call(s) in your output, 0 returned (missing: `get_weather`).  → <work>/reports/request-0001/vllm-0.34.0-internlm-output.md

✗ #2
toolcall-check · vllm 0.34.0 · --tool-call-parser internlm · server vllm 0.34.0

✗ Your server streamed a wrong result, and the internlm parser causes it: 1 tool call(s) in your output, 0 returned (missing: `get_weather`).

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

Full report (ready to attach to an issue): <work>/reports/request-0002/vllm-0.34.0-internlm-output.md
Open the issue: https://github.com/vllm-project/vllm/issues/new?title=%5BBug%5D%3A%20internlm%20tool%20parser%3A%201%20tool%20call%28s%29%20written%2C%200%20returned%20%28missing%3A%20%60get_weather%60%29%20when%20several%20tokens%20share%20a%20stream%20delta


```
