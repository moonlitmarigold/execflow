"""Errors raised by the engine, checks and flows."""

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .exec import Exec


class UnknownExecType(Exception):
    """Raised when an exec matches none of the types an engine knows."""

    def __init__(self, unknown_exec:Any, _types:"tuple[type[Exec], ...]") -> None:
        # TODO: Custom Error Message
        ...


class CheckFailed(Exception):
    """Raised by the `run()` of a check to fail with a reason, e.g. `raise CheckFailed("disk is 95% full")`."""


class OrderingCantResolve(Exception):
    """Raised when two steps of a group provide the same output, so it isn't clear which one the others wait for."""

    def __init__(self, exec1:str, exec2:str, name:str, value:str) -> None:
        """Takes the names of the two steps, of the group, and of the output that both provide."""
        # TODO: Custom Error Message
        ...
