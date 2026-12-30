"""The engine that runs execs through a stack of layers and turns their errors into results."""

from dataclasses import dataclass

from wide_events import log_event
from wide_events.results import ExecResult, MultiResult, StatusCount

from ..dependency import DependencyScope, InjectionDependency
from ..error import UnknownExecType
from ..exec import Exec
from ..flow import Flow, Group, Sequence
from ..function import FunctionExec
from ..inject import inject_args
from .flow_handler import FlowHandler
from .info import ExecInfo
from .layer import LayerHandler
from .logic_handler import LogicHandler


@dataclass
class BaseEngine:
    """Runs execs with injected arguments and provides their outputs to its scope.

    The scope is open from the start, with the `NEEDS` of the layers loaded; close it with `with engine.scope:`.

    Attributes:
        LAYERS: The layer classes around every exec, outermost first.
        LOGIC_HANDLER: The class that checks an exec before it runs.
        FLOW_HANDLER: The class that runs flows and tells them from plain execs.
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
        try:
            # right after the injection, so they exit after everything the execs load
            self.scope.load_all(need for layer in self.LAYERS for need in layer.NEEDS)
        except BaseException:
            # without an engine nobody could close the scope, and the injection store would stay open
            self.scope.close()
            raise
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

    def run(self, _exec:Exec | FunctionExec, depth:int=0):
        """
        Load the
        :param _exec:
        :return:
        """
        # Create exec info
        exec_type = self.return_exec_type(_exec)
        is_flow_type: bool = self.FLOW_HANDLER.is_flow_type(_exec)
        exec_info = ExecInfo(self, self.scope, _exec, exec_type, is_flow_type, depth)

        # Create exec function
        # TODO: Connect the run_checks
        if is_flow_type:
            func = self.flow_handler.handle_flow
            layer_function_name = "run_flow"
        else:
            func = self.run_exec
            layer_function_name = "run_exec"


        # Determine the handling
        top_layer_function = self.layer_handler.build_layers(func, layer_function_name)
        result = top_layer_function(exec_info)

        return result

    @staticmethod
    @log_event
    def run_exec(exec_info:ExecInfo) -> StatusCount | MultiResult:
        """Runs the exec and returns its `ExecResult`.

        It is failed if `run()` raises; then nothing is provided.
        """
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

    @staticmethod
    @log_event
    def run_check():
        pass
