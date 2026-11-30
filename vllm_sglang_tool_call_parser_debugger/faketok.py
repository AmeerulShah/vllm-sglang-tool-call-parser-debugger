"""A tokenizer stand-in that is faithful where tool-call parsers care.

Parsers look markers up as single tokens (`<tool_call>`, `[TOOL_CALLS]`, ...) and
read token ids to detect them while streaming. This tokenizer treats every marker
the parser needs as one special token and splits ordinary text into word-sized
pieces, about the granularity of a BPE tokenizer. No model download is needed.
"""
from __future__ import annotations

import re

_PIECE = re.compile(r" ?[A-Za-z]+| ?\d{1,3}| ?[^\sA-Za-z\d]|\s+", re.S)

# How ordinary (non-marker) text is cut into tokens. Default: word-sized pieces.
# `vllm_sglang_tool_call_parser_debugger.realtok` swaps in a model's real tokenizer where one is available offline.
_text_splitter = _PIECE.findall


_default_skipped = None  # None: every marker is special


def set_skipped(markers):
    """Which markers decoding with skip_special_tokens drops, for tokenizers built from now on."""
    global _default_skipped
    _default_skipped = markers


def set_text_splitter(fn):
    global _text_splitter
    _text_splitter = fn or _PIECE.findall


class MarkerTokenizer:
    def __init__(self, special_tokens, name="tcdebug/marker-tokenizer", skipped="default"):
        """`special_tokens`: every marker, each one token. `skipped`: the markers the model's tokenizer
        flags "special": true, which decoding with skip_special_tokens drops; the rest are added tokens
        that always stay in the text (most tool markers: Qwen3, DeepSeek V3, GLM-4.5, Kimi K2, MiniMax-M2)."""
        self.name_or_path = name
        self._special = sorted(dict.fromkeys(special_tokens), key=len, reverse=True)
        if skipped == "default":
            skipped = _default_skipped
        self._skipped = set(self._special if skipped is None else skipped)
        self._vocab: dict[str, int] = {}
        self._inv: dict[int, str] = {}
        for t in ["<s>", "</s>", "<unk>"] + self._special:
            self._add(t)
        self._split = re.compile("(" + "|".join(re.escape(t) for t in self._special) + ")") if self._special else None

    def _add(self, piece):
        if piece not in self._vocab:
            i = len(self._vocab)
            self._vocab[piece] = i
            self._inv[i] = piece
        return self._vocab[piece]

    # --- pieces of the HF tokenizer interface parsers use ---
    def tokenize_pieces(self, text):
        out = []
        parts = self._split.split(text) if self._split else [text]
        for p in parts:
            if not p:
                continue
            if p in self._special:
                out.append(p)
            else:
                out.extend(_text_splitter(p))
        return out

    def encode(self, text, add_special_tokens=False, **kw):
        return [self._add(p) for p in self.tokenize_pieces(text)]

    def __call__(self, text, add_special_tokens=False, **kw):
        return {"input_ids": self.encode(text)}

    def decode(self, ids, skip_special_tokens=False, **kw):
        if isinstance(ids, int):
            ids = [ids]
        return "".join(self._inv.get(i, "") for i in ids
                       if not (skip_special_tokens and self._inv.get(i) in self._skipped))

    def convert_ids_to_tokens(self, ids, skip_special_tokens=False):
        if isinstance(ids, int):
            return self._inv.get(ids)
        return [self._inv.get(i) for i in ids]

    def convert_tokens_to_ids(self, tokens):
        # Ordinary text pieces get ids on first sight; markers have fixed ids.
        if isinstance(tokens, str):
            return self._add(tokens)
        return [self._add(t) for t in tokens]

    def convert_tokens_to_string(self, tokens):
        return "".join(tokens)

    def get_vocab(self):
        return dict(self._vocab)

    @property
    def vocab(self):
        return dict(self._vocab)

    @property
    def all_special_tokens(self):
        return [t for t in self._special if t in self._skipped]

    @property
    def all_special_ids(self):
        return [self._vocab[t] for t in self._special if t in self._skipped]

    @property
    def added_tokens_encoder(self):
        return {t: self._vocab[t] for t in self._special}

    bos_token, eos_token, unk_token, pad_token = "<s>", "</s>", "<unk>", "</s>"
    bos_token_id, eos_token_id, unk_token_id, pad_token_id = 0, 1, 2, 1

    def __len__(self):
        return 1 << 20

    @property
    def vocab_size(self):
        return 1 << 20

    def num_special_tokens_to_add(self):
        return 0

    def get_added_vocab(self):
        return self.added_tokens_encoder
