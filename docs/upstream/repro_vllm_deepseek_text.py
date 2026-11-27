"""vLLM: DeepSeek V3/V3.1 streaming drops the last token of text before a tool call.

No GPU, no model download. Run: python repro_vllm_deepseek_text.py
"""
from vllm.entrypoints.openai.chat_completion.protocol import ChatCompletionRequest
from vllm.tool_parsers.deepseekv31_tool_parser import DeepSeekV31ToolParser

B, E, CB, CE, SEP = "<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>", "<｜tool▁call▁end｜>", "<｜tool▁sep｜>"
VOCAB = {B: 128806, E: 128807, CB: 128808, CE: 128809, SEP: 128814}  # DeepSeek-V3 ids, "special": false


class Tok:
    def get_vocab(self):
        return VOCAB


TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}}}}}]
req = ChatCompletionRequest(model="m", messages=[{"role": "user", "content": "hi"}], tools=TOOLS)

# Deltas as a server sends them with several tokens per delta (MTP / stream_interval > 1):
# the final "." of the text shares a delta with the two start tokens.
deltas = [
    ("Let me check", [1, 2, 3]),
    ("." + B + CB, [4, VOCAB[B], VOCAB[CB]]),
    ("get_weather", [5]),
    (SEP, [VOCAB[SEP]]),
    ('{"city": "Paris"}', [6]),
    (CE, [VOCAB[CE]]),
    (E, [VOCAB[E]]),
]

p = DeepSeekV31ToolParser(Tok())
prev_text, prev_ids, content = "", [], ""
for text, ids in deltas:
    cur_text, cur_ids = prev_text + text, prev_ids + ids
    d = p.extract_tool_calls_streaming(prev_text, cur_text, text, prev_ids, cur_ids, ids, req)
    if d and d.content:
        content += d.content
    prev_text, prev_ids = cur_text, cur_ids

print("streamed content:", repr(content))  # 'Let me check'  (the '.' is gone)
print("non-streaming:   ", repr(p.extract_tool_calls(prev_text, req).content))  # 'Let me check.'
