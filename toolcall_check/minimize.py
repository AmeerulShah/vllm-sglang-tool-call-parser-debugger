"""Shrink a failing delta split to the smallest one that still fails.

Starts from a split that breaks the parser and splits deltas back into single
tokens wherever the failure survives. What is left names exactly which tokens
must arrive together for the bug to happen: the core of a bug report.
"""
from __future__ import annotations


def minimize(fails, groups):
    """`fails(groups) -> bool`. Returns the smallest failing grouping found."""
    groups = [list(g) for g in groups]
    changed = True
    while changed:
        changed = False
        # 1. try breaking a whole delta into single tokens
        for i, g in enumerate(groups):
            if len(g) > 1:
                cand = groups[:i] + [[t] for t in g] + groups[i + 1:]
                if fails(cand):
                    groups, changed = cand, True
                    break
        if changed:
            continue
        # 2. try peeling one token off either end of a delta
        for i, g in enumerate(groups):
            if len(g) > 1:
                for cand in (groups[:i] + [[g[0]], g[1:]] + groups[i + 1:],
                             groups[:i] + [g[:-1], [g[-1]]] + groups[i + 1:]):
                    if fails(cand):
                        groups, changed = cand, True
                        break
            if changed:
                break
    return groups


def describe(groups):
    """The deltas that carry more than one token, as the reader should see them."""
    return ["".join(g) for g in groups if len(g) > 1]
