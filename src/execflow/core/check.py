"""The execs that check something: they fail when they return something falsy."""

from dataclasses import dataclass, field
from typing import Any, ClassVar

from .exec import Exec
from .function import FunctionExec


@dataclass(frozen=True)
class Check(Exec):
    """An exec that is ok only if `run()` returns something truthy::

        @dataclass(frozen=True)
        class HasTag(Check):
            tag: str

            def run(self, image):
                return image.endswith(self.tag)

        HasTag(":1"), image = "web:1" -> success
        HasTag(":2"), image = "web:1" -> failed
        run() raises CheckFailed(...) -> failed, with the reason
        run() raises anything else    -> failed, with the exception

    A `run()` without a return fails too, as None is falsy. A failed check provides no outputs.

    TODO: no engine uses `succeeded()`, `CheckFailed` and `warn` yet, so a falsy return still counts as ok until checks
    have their own method.

    Attributes:
        warn: Whether a falsy return or a `CheckFailed` is only a warning, which is still ok. Any other exception
            fails the check either way.
    """

    warn: ClassVar[bool] = False

    def succeeded(self, value: Any) -> bool:
        """Returns whether `value`, the return value of `run()`, is truthy."""
        return bool(value)


# FunctionExec first: Check inherits `output` and `NEEDS` as class variables, which would hide its fields
@dataclass(frozen=True)
class FunctionCheck(FunctionExec, Check):
    """A check made of a function, with the fields of `FunctionExec`::

        def is_healthy(url, timeout): ...

        Sequence("deploy", (Restart(),), on_verify=(FunctionCheck(is_healthy, {"timeout": 5}, warn=True),))

    Attributes:
        warn: Whether a failure is only a warning, see `Check`.
    """

    warn: bool = field(default=False, kw_only=True)
