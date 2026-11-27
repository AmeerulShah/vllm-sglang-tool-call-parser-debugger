"""Get the model's raw output (special tokens kept) from a server response.

Send the failing request again with "return_token_ids": true (vLLM and SGLang both accept it), save the
JSON response, and run: toolcall-check --parser X --response resp.json --tokenizer <model>
"""
from __future__ import annotations


def token_ids_from_response(resp):
    """The output token ids of the first choice, from a chat completion response (or a bare list)."""
    if isinstance(resp, list) and all(isinstance(x, int) for x in resp):
        return resp
    choice = (resp.get("choices") or [{}])[0]
    for key in ("token_ids", "output_token_ids", "output_ids"):
        ids = choice.get(key) or resp.get(key)
        if ids:
            return ids[0] if ids and isinstance(ids[0], list) else ids
    raise ValueError('no token ids in this response: send the request with "return_token_ids": true')


def raw_output_from_response(resp, tokenizer_name, tokenizer=None):
    ids = token_ids_from_response(resp)
    if tokenizer is None:
        if not tokenizer_name:
            raise SystemExit("--response needs --tokenizer <the model's Hugging Face id or local path>")
        from transformers import AutoTokenizer
        tokenizer = AutoTokenizer.from_pretrained(tokenizer_name)
    return tokenizer.decode(ids, skip_special_tokens=False)
