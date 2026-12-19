"""Monotonic time shared by the HTTP request and its synchronous handlers."""

from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

# Leave five seconds before the evaluator's 20s cut-off for the session commit
# and network overhead. This is a work budget, not a timer that kills a POST.
WORK_SECONDS = 15.0
_end: ContextVar[float | None] = ContextVar("digicell_work_deadline", default=None)


@contextmanager
def turn_budget(seconds=WORK_SECONDS):
    outer = _end.get()
    deadline = monotonic() + seconds
    token = _end.set(deadline if outer is None else min(outer, deadline))
    try:
        yield
    finally:
        _end.reset(token)


def available(limit: float) -> float:
    end = _end.get()
    return limit if end is None else min(limit, max(0.0, end - monotonic()))
