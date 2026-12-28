"""The engine that runs execs through a stack of layers and turns their errors into results."""

from .dependency import DependencyScope, InjectionDependency
from .inject import inject_args
from .exec import Exec
from .function import FunctionExec
from .flow import Flow, Group, Sequence
from .error import UnknownExecType
from typing import Callable
from dataclasses import dataclass
from wide_events import log_event
from wide_events.results import ExceptionResult, ExecResult

@dataclass
class ExecInfo:
    """What a layer gets to know about the exec it runs.

    Attributes:
        engine: The engine that runs the exec.
        scope: The scope the outputs are provided to.
        _exec: The exec or flow to run.
        exec_type: The entry of `BaseEngine.EXEC_TYPES` the exec matched.
        is_flow: Whether the exec is a `Flow`.
    """

    engine: "BaseEngine"
    scope: DependencyScope
    _exec: Flow | Exec
    exec_type: type
    is_flow: bool


class Layer:
    """One step around the run of an exec; subclasses override `run_exec()` and call `get_result` to go on.

    Attributes:
        get_result: The next layer's `run_exec()`, or the innermost function.
    """

    def __init__(self, get_result):
        self.get_result = get_result

    def run_exec(self, exec_info:ExecInfo):
        """Returns the result of the next layer."""
        return self.get_result(exec_info)

class FlowHandler:
    """Tells flows and plain execs apart."""

    @staticmethod
    def is_flow_type(_exec):
        """Returns whether the class `_exec` is a `Flow`."""
        if issubclass(_exec, Flow):
            return True
        return False

class LogicHandler:
    """Checks an exec before it runs; a draft that accepts everything."""

    def verify_exec_logic(self, _type, start_exec):
        """
        TODO: Implement
        Raise if the logic doesnt match
        :param _type:
        :param start_exec:
        :return:
        """
        return True

class LayerHandler:
    """Wraps a function in the layers of an engine.

    Attributes:
        stacks: The layer classes, outermost first.
    """

    def __init__(self, stacks:tuple[type[Layer],]):
        self.stacks = stacks

    def build_layers(self, func:Callable):
        """Returns `func` wrapped in the layers, or `func` itself without any."""
        if not self.stacks:
            return func
        for stack in reversed(self.stacks):
            func = stack(func).run_exec
        return func

@dataclass
class BaseEngine:
    """Runs execs with injected arguments and provides their outputs to its scope.

    The scope is open from the start; close it with `with engine.scope:`.

    Attributes:
        LAYERS: The layer classes around every exec, outermost first.
        LOGIC_HANDLER: The class that checks an exec before it runs.
        FLOW_HANDLER: The class that tells flows and plain execs apart.
        LAYER_HANDLER: The class that builds the layers.
        EXEC_TYPES: The classes an exec is matched against, in order.
    """

    LAYERS:tuple = tuple()
    LOGIC_HANDLER = LogicHandler
    FLOW_HANDLER = FlowHandler
    LAYER_HANDLER = LayerHandler

    EXEC_TYPES = (FunctionExec, Exec, Group, Sequence)

    def __post_init__(self):
        self.scope = DependencyScope()
        # the scope owns the injection store: closing the scope closes it
        self.scope.load(InjectionDependency)
        self.scope.provide(scope=self.scope)
        self.logic_handler = self.LOGIC_HANDLER()
        self.flow_handler = self.FLOW_HANDLER()
        self.layer_handler = self.LAYER_HANDLER(self.LAYERS)

    def return_exec_type(self, unknown_exec:Flow | Exec):
        """Returns the first of `EXEC_TYPES` that `unknown_exec` is an instance of.

        Raises:
            UnknownExecType: If it matches none of them.
        """
        for _type in self.EXEC_TYPES:
            if isinstance(unknown_exec, _type):
                return _type
        raise UnknownExecType(unknown_exec, self.EXEC_TYPES)


    def start(self, start_exec:Flow | Exec):
        """
        1. Start the result gathering system
        2. Check the groups for missing values before anything gets executed.
        3. Load all the dependencies needed.
        :param start_exec:
        :return:
        """

        exec_type = self.return_exec_type(start_exec)

        # Raises if logic does not match
        self.logic_handler.verify_exec_logic(exec_type, start_exec)

        # the NEEDS of every nested step, then their DEPENDS_ON chains; what the scope already has is skipped
        self.scope.load_all(start_exec.needs())

    def build_stack(self,):
        pass

    def run(self, _exec:Exec | FunctionExec):
        """
        Load the
        :param _exec:
        :return:
        """
        # Create exec info
        exec_type = self.return_exec_type(_exec)
        is_flow_type: bool = self.FLOW_HANDLER.is_flow_type(_exec)
        exec_info = ExecInfo(self, self.scope, _exec, exec_type, is_flow_type)

        # Create exec function
        if is_flow_type:
            func = lambda _:1
        else:
            func = self.run_exec

        # Determine the handling
        top_layer_function = self.layer_handler.build_layers(func)
        result = top_layer_function(exec_info)

        return result

    @staticmethod
    @log_event
    def run_exec(exec_info:ExecInfo):
        """Runs the exec and returns its `ExecResult`; an exception becomes a failed result."""
        _exec, engine = exec_info._exec, exec_info.engine
        name:str = _exec.exec_name
        try:
            # Start with the injected args
            result = inject_args(_exec.run)()

            # save the new outputs
            new_vars = _exec.named_outputs(result)
            engine.scope.provide(**new_vars)

            return ExecResult.success(name)
        except Exception as ex:
            return ExecResult.from_exception(name, ex)


