"""The execs that check something: they fail when they return something falsy."""

from dataclasses import dataclass
from typing import Any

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
        run() raises                  -> failed, with the exception

    A `run()` without a return fails too, as None is falsy. A failed check provides no outputs.

    TODO: no engine calls `succeeded()` yet, so a falsy return still counts as ok until checks have their own handler.
    """

    def succeeded(self, value: Any) -> bool:
        """Returns whether `value`, the return value of `run()`, is truthy."""
        return bool(value)


# FunctionExec first: Check inherits `output` and `NEEDS` as class variables, which would hide its fields
@dataclass(frozen=True)
class FunctionCheck(FunctionExec, Check):
    """A check made of a function, with the fields of `FunctionExec`::

        def is_healthy(url, timeout): ...

        Sequence("deploy", (Restart(),), on_verify=(FunctionCheck(is_healthy, {"timeout": 5}),))
    """
