"""Real model tokenizers that work offline, used to confirm findings on true token boundaries.

Only the way ordinary text is cut into tokens comes from the real tokenizer; markers
stay single special tokens, as they are in the model's vocabulary.
"""
from __future__ import annotations


def _incremental(decode, ids):
    """Text each token adds, so byte-level and sentencepiece tokens round-trip exactly."""
    out, prev = [], ""
    for i in range(len(ids)):
        cur = decode(ids[: i + 1])
        if cur.endswith("\ufffd"):  # inside a multi-byte character: wait for the rest
            continue
        out.append(cur[len(prev):])
        prev = cur
    return out


def mistral_splitter(version="v3"):
    """Mistral's own tokenizer (v3: Mistral 7B v0.3 / Mixtral; v7: Mistral Large 2411), bundled
    with mistral-common, so no download is needed."""
    from mistral_common.tokens.tokenizers.mistral import MistralTokenizer

    tk = getattr(MistralTokenizer, version)().instruct_tokenizer.tokenizer

    def split(text):
        # Sentencepiece drops one leading space when decoding from the start; keep it with a sentinel.
        ids = tk.encode("a" + text, bos=False, eos=False)
        pieces = _incremental(lambda x: tk.decode(x), ids)
        joined = "".join(pieces)
        assert joined.startswith("a"), joined[:20]
        pieces[0] = pieces[0][1:]
        pieces = [p for p in pieces if p]
        if "".join(pieces) != text:  # never test on text the model would not have produced
            raise ValueError(f"round-trip mismatch: {text!r} -> {''.join(pieces)!r}")
        return pieces

    return split


SPLITTERS = {"mistral-v3": lambda: mistral_splitter("v3"), "mistral-v7": lambda: mistral_splitter("v7")}


# --- Pre-tokenizers -------------------------------------------------------------------------
# A byte-level BPE tokenizer never merges across its pre-tokenizer's boundaries, so cutting
# text at pre-token boundaries only creates delta boundaries the real tokenizer also has.
# Patterns copied from each model's tokenizer.json.
import regex as _re

_QWEN = _re.compile(r"""(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+""")
_LLAMA3 = _re.compile(r"""(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}{1,3}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+""")
_DS_NUM = _re.compile(r"\p{N}{1,3}")
_DS_CJK = _re.compile(r"[一-龥぀-ゟ゠-ヿ]+")
_DS_REST = _re.compile(r"""[!"#$%&'()*+,\-./:;<=>?@\[\\\]^_`{|}~][A-Za-z]+|[^\r\n\p{L}\p{P}\p{S}]?[\p{L}\p{M}]+| ?[\p{P}\p{S}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+""")


def _isolated(pattern, pieces):
    """Hugging Face `Split(behavior="Isolated")`: matches and the gaps between them."""
    out = []
    for p in pieces:
        pos = 0
        for m in pattern.finditer(p):
            if m.start() > pos:
                out.append(p[pos:m.start()])
            out.append(m.group())
            pos = m.end()
        if pos < len(p):
            out.append(p[pos:])
    return out


def qwen(text):
    return _QWEN.findall(text)


def llama3(text):
    return _LLAMA3.findall(text)


def deepseek(text):
    return _isolated(_DS_REST, _isolated(_DS_CJK, _isolated(_DS_NUM, [text])))


SPLITTERS.update({"qwen": lambda: qwen, "llama3": lambda: llama3, "deepseek": lambda: deepseek})
