"""The layer that measures how long execs and flows run."""

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from time import perf_counter

from wide_events.results import ExecResult, MultiResult

from .info import ExecInfo
from .layer import Layer


class TimingLayer(Layer):
    """Fills in `started_at` and `duration_ms` of every result::

        ExecResult(build): success -> started_at=2026-12-30 14:07:00+00:00, duration_ms=12.34

    It belongs innermost, so it measures only the work and the other layers can read the time. A flow's time covers all
    its steps, also those of `on_verify` and `on_teardown`. Nothing is measured if the run raises, as there is no
    result.
    """

    def wrap_run(self, get_result:Callable, exec_info:ExecInfo) -> ExecResult | MultiResult:
        """Returns the result of the next layer with its start, in UTC, and its duration."""
        # perf_counter for the duration, as the wall clock can jump
        started_at, start = datetime.now(UTC), perf_counter()
        result = get_result(exec_info)
        return replace(result, started_at=started_at, duration_ms=(perf_counter() - start) * 1000)
