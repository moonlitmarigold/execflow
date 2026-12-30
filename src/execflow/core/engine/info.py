"""What the engine passes through its layers and handlers for each exec."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..dependency import DependencyScope
from ..exec import Exec
from ..flow import Flow
from ..check import Check

if TYPE_CHECKING:
    from .base import BaseEngine
    from .layer import Layer


@dataclass
class ExecInfo:
    """What a layer gets to know about the exec it runs.

    Attributes:
        engine: The engine that runs the exec.
        scope: The scope the outputs are provided to.
        _exec: The exec or flow to run.
        exec_type: The entry of `BaseEngine.EXEC_TYPES` the exec matched.
        is_flow: Whether the exec is a `Flow`.
        depth: How many flows the exec is nested in.
        stacks: The layers around this run, outermost first.
    """

    engine: "BaseEngine"
    scope: DependencyScope
    _exec: Flow | Exec | Check
    exec_type: type[Exec]
    is_flow: bool
    depth:int
    stacks:"list[Layer]" = field(default_factory=list)
