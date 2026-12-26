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
    engine: "BaseEngine"
    scope: DependencyScope
    _exec: Flow | Exec
    exec_type: type
    is_flow: bool


class Layer:

    def __init__(self, get_result):
        self.get_result = get_result

    def run_exec(self, exec_info:ExecInfo):
        return self.get_result(exec_info)

class FlowHandler:

    @staticmethod
    def is_flow_type(_exec):
        if issubclass(_exec, Flow):
            return True
        return False

class LogicHandler:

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

    def __init__(self, stacks:tuple[type[Layer],]):
        self.stacks = stacks

    def build_layers(self, func:Callable):
        if not self.stacks:
            return func
        for stack in reversed(self.stacks):
            func = stack(func).run_exec
        return func

@dataclass
class BaseEngine:
    """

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

        #TODO: Load dependencies recursively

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

        func = self.run_exec

        # Determine the handling
        top_layer_function = self.layer_handler.build_layers(func)
        result = top_layer_function(exec_info)

        return result

    @staticmethod
    @log_event
    def run_exec(exec_info:ExecInfo):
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


