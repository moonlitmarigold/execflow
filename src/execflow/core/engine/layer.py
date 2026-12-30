"""The layers around every exec, and the handler that stacks them."""

from typing import Callable, ClassVar

from ..dependency import Dependency
from .info import ExecInfo


class Layer:
    """One step around the run of an exec; subclasses override `run_exec()` or `run_flow()` and call `get_result` to go on.

    A layer is built anew for every exec, so what it keeps between execs belongs in a dependency::

        class ReportLayer(Layer):
            NEEDS = (TerminalDependency,)

            def run_exec(self, exec_info):
                exec_info.scope.get(TerminalDependency).print(exec_info._exec.exec_name)
                return super().run_exec(exec_info)

    Attributes:
        NEEDS: The dependencies the layer reads through the scope; the engine loads them when it is created.
        get_result: The same method of the next layer, or the innermost function.
    """

    NEEDS: ClassVar[tuple[type[Dependency], ...]] = ()

    def __init__(self, get_result):
        self.get_result = get_result

    def run_exec(self, exec_info:ExecInfo):
        """Returns the result of the next layer."""
        return self.get_result(exec_info)

    def run_flow(self, exec_info:ExecInfo):
        """Returns the result of the next layer, for a flow."""
        return self.get_result(exec_info)

    def run_check(self, exec_info:ExecInfo):
        """Returns the result of the next layer, for a check."""
        return self.get_result(exec_info)

    def load_dependencies(self):
        return


class LayerHandler:
    """Wraps a function in the layers of an engine.

    Attributes:
        stacks: The layer classes, outermost first.
    """

    def __init__(self, stacks:tuple[type[Layer],]):
        self.stacks = stacks

    def build_layers(self, func:Callable, layer_function:str):
        """Returns `func` wrapped in the layers, or `func` itself without any."""
        if not self.stacks:
            return func
        for stack in reversed(self.stacks):
            func = getattr(stack(func), layer_function)
        return func
