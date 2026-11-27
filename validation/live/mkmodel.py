"""A tiny local model directory (Qwen2 config, byte-level BPE tokenizer with real tool-call markers as added tokens).
vLLM's server needs one to start; no weights are loaded.
    python mkmodel.py DIR [EXTRA.json]     EXTRA: {"markers": [...], "special": [...]} added to the defaults"""
import json, os, sys
from tokenizers import Tokenizer, models, pre_tokenizers, decoders, trainers
d = sys.argv[1]; os.makedirs(d, exist_ok=True)
specials = ["<|endoftext|>", "<|im_start|>", "<|im_end|>"]
markers = ["<tool_call>", "</tool_call>", "<think>", "</think>",
           "<|action_start|>", "<|action_end|>", "<|plugin|>",                                   # InternLM2
           "<｜tool▁calls▁begin｜>", "<｜tool▁calls▁end｜>", "<｜tool▁call▁begin｜>", "<｜tool▁call▁end｜>",
           "<｜tool▁sep｜>"]                                                                    # DeepSeek V3.1
extra = json.load(open(sys.argv[2])) if len(sys.argv) > 2 else {}
specials += [t for t in extra.get("special", []) if t not in specials]
markers = [m for m in markers if m not in specials]
markers += [m for m in extra.get("markers", []) if m not in markers and m not in specials]
tok = Tokenizer(models.BPE())
tok.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
tok.decoder = decoders.ByteLevel()
corpus = ["What's the weather in Paris? Sure, let me check. Done.", '{"name": "get_weather", "arguments": {"city": "Paris"}}',
          "The weather in Paris is sunny today, 21 degrees."] * 50
tok.train_from_iterator(corpus, trainers.BpeTrainer(vocab_size=600, special_tokens=specials,
                                                    initial_alphabet=pre_tokenizers.ByteLevel.alphabet()))
from tokenizers import AddedToken
tok.add_special_tokens([AddedToken(m, special=False, normalized=False) for m in markers])
tok.add_special_tokens([AddedToken(m, special=True, normalized=False) for m in specials[3:]])
tok.save(os.path.join(d, "tokenizer.json"))
added = {str(tok.token_to_id(t)): {"content": t, "special": t in specials, "lstrip": False, "rstrip": False,
         "normalized": False, "single_word": False} for t in specials + markers}
tmpl = ("{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}<|im_end|>\n{% endfor %}"
        "{% if tools %}<|im_start|>system\nTools: {{ tools | tojson }}<|im_end|>\n{% endif %}"
        "{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}")
json.dump({"tokenizer_class": "Qwen2TokenizerFast", "eos_token": "<|im_end|>", "pad_token": "<|endoftext|>",
           "added_tokens_decoder": added, "chat_template": tmpl, "model_max_length": 4096},
          open(os.path.join(d, "tokenizer_config.json"), "w"), indent=1)
json.dump({"architectures": ["Qwen2ForCausalLM"], "model_type": "qwen2", "hidden_size": 64, "intermediate_size": 128,
           "num_attention_heads": 4, "num_key_value_heads": 2, "num_hidden_layers": 1, "vocab_size": tok.get_vocab_size(),
           "max_position_embeddings": 4096, "rms_norm_eps": 1e-6, "torch_dtype": "float32", "eos_token_id": tok.token_to_id("<|im_end|>"),
           "bos_token_id": None, "tie_word_embeddings": True}, open(os.path.join(d, "config.json"), "w"), indent=1)
print("vocab", tok.get_vocab_size(), {m: tok.token_to_id(m) for m in markers})
