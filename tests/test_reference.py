"""The independent reading of model output: no engine needed."""
from vllm_sglang_tool_call_parser_debugger.reference import read

TOOLS = [{"type": "function", "function": {"name": "get_weather", "parameters": {
    "type": "object", "properties": {"city": {"type": "string"}, "days": {"type": "integer"}}}}}]


def test_hermes_call_and_text():
    r = read("hermes", 'Checking.\n<tool_call>\n{"name": "get_weather", "arguments": {"city": "Paris"}}\n</tool_call>')
    assert r["calls"] == [{"name": "get_weather", "args": {"city": "Paris"}}]
    assert r["content"].strip() == "Checking."


def test_quoted_markup_is_not_a_call():
    r = read("hermes", 'Use this:\n```\n<tool_call>{"name": "get_weather", "arguments": {}}</tool_call>\n```')
    assert r["calls"] == [] and r["quoted"] == 1


def test_qwen3_coder_types_from_schema():
    out = "<tool_call>\n<function=get_weather>\n<parameter=city>\n42\n</parameter>\n<parameter=days>\n3\n</parameter>\n</function>\n</tool_call>"
    r = read("qwen3_coder", out, TOOLS)
    assert r["calls"] == [{"name": "get_weather", "args": {"city": "42", "days": 3}}]


def test_qwen3_coder_missing_closing_tag():
    out = "<tool_call>\n<function=get_weather>\n<parameter=city>\nParis\n</function>\n</tool_call>"
    assert read("qwen3_coder", out, TOOLS)["calls"][0]["args"] == {"city": "Paris"}


def test_deepseek_v31_two_calls_wrappers_stripped():
    out = ("Sure.<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{\"city\": \"Paris\"}<｜tool▁call▁end｜>"
           "<｜tool▁call▁begin｜>get_weather<｜tool▁sep｜>{\"city\": \"Rome\"}<｜tool▁call▁end｜><｜tool▁calls▁end｜>")
    r = read("deepseek_v31", out)
    assert [c["args"]["city"] for c in r["calls"]] == ["Paris", "Rome"]
    assert r["content"] == "Sure."


def test_glm47_compact():
    r = read("glm47", "<tool_call>get_weather<arg_key>city</arg_key><arg_value>Paris</arg_value></tool_call>", TOOLS)
    assert r["calls"] == [{"name": "get_weather", "args": {"city": "Paris"}}]


def test_mistral_v11_and_pre_v11():
    assert read("mistral", '[TOOL_CALLS]get_weather[ARGS]{"city": "Paris"}')["calls"][0]["args"] == {"city": "Paris"}
    r = read("mistral_pre_v11", '[TOOL_CALLS] [{"name": "get_weather", "arguments": {"city": "Paris"}}]')
    assert r["calls"] == [{"name": "get_weather", "args": {"city": "Paris"}}]


def test_plain_text_has_no_calls():
    assert read("hermes", "The weather in Paris is sunny.")["calls"] == []


def test_unknown_format_claims_nothing():
    assert read("gemma4", "<|tool_call>call:f{}<tool_call|>") is None


def test_olmo3_calls_with_json_literals():
    r = read("olmo3", '<function_calls>\nget_weather(city="Paris", hot=true)\nget_time(tz=null)\n</function_calls>')
    assert r["calls"] == [{"name": "get_weather", "args": {"city": "Paris", "hot": True}},
                          {"name": "get_time", "args": {"tz": None}}]
    assert read("olmo3", "<p>hello")["calls"] == []
