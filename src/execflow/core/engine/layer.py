"""The layers around every exec, and the handler that stacks them."""

from collections.abc import Callable
from typing import TYPE_CHECKING, ClassVar

from wide_events.results import ExecResult, MultiResult

from ..dependency import Dependency
from .info import ExecInfo

if TYPE_CHECKING:
    from .base import BaseEngine

# what a layer calls to go on: the next layer, or the innermost function
type GetResult = Callable[[ExecInfo], ExecResult | MultiResult]


class Layer:
    """One step around the run of an exec; subclasses override one of its methods and call `get_result` to go on::

        wrap_run()                           every exec, flow and check
        run_exec(), run_flow(), run_check()  only that kind

    `wrap_run()` is around `get_result`, so it also runs in a layer that overrides `run_exec()`.

    A layer is built anew for every exec, so what it keeps between execs belongs in a dependency::

        class ReportLayer(Layer):
            NEEDS = (TerminalDependency,)

            def run_exec(self, exec_info):
                exec_info.scope.get(TerminalDependency).print(exec_info._exec.exec_name)
                return super().run_exec(exec_info)

    Attributes:
        NEEDS: The dependencies the layer reads through the scope; the engine loads them when it is created.
        get_result: The same method of the next layer, or the innermost function, called through
            `wrap_run()`.
    """

    NEEDS: ClassVar[tuple[type[Dependency], ...]] = ()

    def __init__(self, get_result:GetResult) -> None:
        self.get_result = lambda info: self.wrap_run(get_result, info)

    def wrap_run(self, get_result:GetResult, exec_info:ExecInfo) -> ExecResult | MultiResult:
        """Returns the result of `get_result`, the next layer. Not `self.get_result`, which would call this again."""
        return get_result(exec_info)

    def run_exec(self, exec_info:ExecInfo) -> ExecResult:
        """Returns the result of the next layer, for a plain exec."""
        return self.get_result(exec_info)

    def run_flow(self, exec_info:ExecInfo) -> MultiResult:
        """Returns the result of the next layer, for a flow."""
        return self.get_result(exec_info)

    def run_check(self, exec_info:ExecInfo) -> ExecResult:
        """Returns the result of the next layer, for a check."""
        return self.get_result(exec_info)

    def load_dependencies(self) -> None:
        """Does nothing; the engine doesn't call it yet and loads `NEEDS` itself."""
        return


class LayerHandler:
    """Wraps a function in the layers of an engine.

    Attributes:
        stacks: The layer classes, outermost first.
        engine: The engine that the layers belong to.
    """

    def __init__(self, stacks:tuple[type[Layer], ...], engine:"BaseEngine") -> None:
        self.stacks = stacks
        self.engine = engine

    def build_layers(self, func:GetResult, layer_function:str) -> tuple[GetResult, list[Layer]]:
        """Returns `func` wrapped in the layers, and the new layers, outermost first.

        A layer without a method called `layer_function` only wraps with `wrap_run()`, so a new entry in
        `BaseEngine.EXEC_TYPES` needs no change to the layers.
        """
        layers = []
        for stack in reversed(self.stacks):
            layer = stack(func)
            layers.insert(0, layer)
            func = getattr(layer, layer_function, layer.get_result)
        return func, layers
