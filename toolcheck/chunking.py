"""Ways the server can split one model output into stream deltas.

A server may emit one token per delta, or several (speculative decoding, MTP,
stream intervals, async scheduling, load). A correct parser gives the same
result for every split, so each strategy is a test of that.
"""
from __future__ import annotations

import random


def one_token(tokens, markers):
    return [[t] for t in tokens]


def all_at_once(tokens, markers):
    return [list(tokens)]


def every(k):
    def f(tokens, markers):
        return [tokens[i:i + k] for i in range(0, len(tokens), k)]
    f.__name__ = f"every_{k}"
    return f


def marker_with_neighbors(tokens, markers):
    """Each marker shares its delta with the token before and after it: the split behind
    bugs like 'start and end tokens land in the same delta'."""
    out, cur = [], []
    i = 0
    while i < len(tokens):
        if tokens[i] in markers:
            if cur:
                prev = cur.pop()
                if cur:
                    out.append(cur)
                cur = [prev]
            cur.append(tokens[i])
            if i + 1 < len(tokens):
                cur.append(tokens[i + 1])
                i += 1
            out.append(cur)
            cur = []
        else:
            cur.append(tokens[i])
            if len(cur) >= 1:
                out.append(cur)
                cur = []
        i += 1
    if cur:
        out.append(cur)
    return out


def markers_together(tokens, markers):
    """Consecutive markers and the short text between them arrive in one delta."""
    out, cur = [], []
    for t in tokens:
        cur.append(t)
        if t not in markers and (len(cur) > 1 or cur[0] not in markers):
            pass
        if t in markers:
            continue
        if len(cur) >= 3:
            out.append(cur)
            cur = []
    if cur:
        out.append(cur)
    return out


def random_split(seed, max_k=6):
    def f(tokens, markers):
        r = random.Random(seed)
        out, i = [], 0
        while i < len(tokens):
            k = r.randint(1, max_k)
            out.append(tokens[i:i + k])
            i += k
        return out
    f.__name__ = f"random_{seed}"
    return f


STRATEGIES = [one_token, all_at_once, every(2), every(3), every(5), marker_with_neighbors, markers_together] + \
             [random_split(s) for s in range(20)]
