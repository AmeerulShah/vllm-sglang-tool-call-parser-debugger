"""Engine-independent helpers."""
from __future__ import annotations

import signal
from contextlib import contextmanager


class Timeout(Exception):
    pass


@contextmanager
def time_limit(sec):
    """A parser that never returns is a finding (hang), not a stuck run."""
    def h(*a):
        raise Timeout(f"no result within {sec} s (hang)")
    old = signal.signal(signal.SIGALRM, h)
    signal.alarm(sec)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)
