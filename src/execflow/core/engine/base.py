"""The engine that runs execs through a stack of layers and turns their errors into results."""

from dataclasses import dataclass

from wide_events import log_event
from wide_events.results import ExecResult, MultiResult

from ..dependency import DependencyScope, InjectionDependency
from ..error import UnknownExecType, CheckFailed
from ..exec import Exec
from ..flow import Flow
from ..inject import inject_args
from ..check import Check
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
        FLOW_HANDLER: The class that runs flows.
        LAYER_HANDLER: The class that builds the layers.
        EXEC_TYPES: The method that runs each kind of exec, by its class. The engine and the layers both have a method
            of that name. The closest class of an exec wins, so the order doesn't matter.
    """

    LAYERS:tuple = tuple()
    LOGIC_HANDLER = LogicHandler
    FLOW_HANDLER = FlowHandler
    LAYER_HANDLER = LayerHandler

    EXEC_TYPES = {
        Flow: "run_flow",
        Exec: "run_exec",
        Check: "run_check",
    }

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

    def return_exec_type(self, unknown_exec:Flow | Exec) -> type:
        """Returns the class in `EXEC_TYPES` that is closest to the class of `unknown_exec`::

            Group("ship", ...)  -> Group, Flow, Exec    -> Flow
            FunctionExec(build) -> FunctionExec, Exec   -> Exec

        Raises:
            UnknownExecType: If it matches none of them.
        """
        for _type in type(unknown_exec).__mro__:
            if _type in self.EXEC_TYPES:
                return _type
        raise UnknownExecType(unknown_exec, tuple(self.EXEC_TYPES))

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

    def run(self, _exec:Exec, depth:int=0) -> ExecResult | MultiResult:
        """Returns the result of `_exec`, run through the layers by the method that `EXEC_TYPES` names for it.

        Args:
            depth: How many flows the exec is nested in.
        """
        exec_type = self.return_exec_type(_exec)
        name = self.EXEC_TYPES[exec_type]
        exec_info = ExecInfo(self, self.scope, _exec, exec_type, isinstance(_exec, Flow), depth)

        # the layers have a method of the same name
        return self.layer_handler.build_layers(getattr(self, name), name)(exec_info)

    def run_flow(self, exec_info:ExecInfo) -> MultiResult:
        """Returns the result of the flow, which the `FLOW_HANDLER` drives."""
        return self.flow_handler.handle_flow(exec_info)

    @staticmethod
    @log_event
    def run_exec(exec_info:ExecInfo) -> ExecResult:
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
    def run_check(exec_info:ExecInfo) -> ExecResult:
        """Runs the check and returns its `ExecResult`; its outputs are provided only if it passed::

            truthy return      -> success
            falsy return       -> failed, or warning with `warn`
            raises CheckFailed -> failed, or warning with `warn`, with the reason as `message`
            raises another     -> failed, with the exception
        """
        _exec, engine = exec_info._exec, exec_info.engine
        name: str = _exec.exec_name

        try:
            # Start with the injected args
            result = inject_args(_exec.run)()
            if not _exec.succeeded(result):
                return ExecResult.warning(name) if _exec.warn else ExecResult.failed(name)

            # save the new outputs
            engine.scope.provide(**_exec.named_outputs(result))
            return ExecResult.success(name)
        except CheckFailed as check_failed:
            reason = str(check_failed)
            return ExecResult.warning(name, reason) if _exec.warn else ExecResult.failed(name, reason)
        except Exception as ex:
            return ExecResult.from_exception(name, ex)
