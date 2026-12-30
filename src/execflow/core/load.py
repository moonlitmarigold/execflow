"""The exec that provides values which are already known."""

from dataclasses import dataclass, field
from typing import Any

from .exec import Exec


@dataclass(frozen=True, init=False)
class LoadArgs(Exec):
    """Provides its keyword arguments, each under its own name::

        Sequence("startup", (LoadArgs(core=Core(), app=AppSettings()), LoadBase()))

        LoadArgs(core=..., app=...) -> core, app
        LoadBase: core, app         ->

    Attributes:
        values: The values by the name they are provided under.
    """

    values: dict[str, Any] = field(hash=False)

    # `self` positional only, so a value can have that name too
    def __init__(self, /, **values: Any) -> None:
        # the dataclass is frozen
        object.__setattr__(self, "values", values)

    @property
    def output(self) -> tuple[str, ...]:
        """The names of the values."""
        return tuple(self.values)

    def run(self) -> dict[str, Any]:
        """Returns the values by name."""
        return self.values
