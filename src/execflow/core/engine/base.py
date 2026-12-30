"""The engine that runs execs through a stack of layers and turns their errors into results."""

from dataclasses import dataclass, field
from typing import Any, ClassVar

from wide_events import log_event
from wide_events.results import ExecResult, MultiResult

from ..dependency import Dependency, DependencyScope
from ..error import UnknownExecType, CheckFailed
from ..exec import Exec
from ..flow import Flow
from ..inject import inject_args
from ..check import Check
from .error_handler import ErrorHandler, ErrorLayer
from .flow_handler import FlowHandler
from .events import ExecEvent
from .info import ExecInfo
from .layer import Layer, LayerHandler
from .logic_handler import LogicHandler
from .timing import TimingLayer


@dataclass
class BaseEngine:
    """Runs execs with injected arguments and provides their outputs to its scope.

    The scope is open from the start, with everything the whole run uses, so logging and the UI are there before the
    first exec. Close it with `with engine.scope:`::

        BaseEngine(LAYERS=(ReportLayer,), NEEDS=(LoggingDependency, Repo), values={"core": Core()})

        provide: scope, core
        load:    LoggingDependency -> Repo -> the NEEDS of ReportLayer
        exit:    in reverse, after everything the execs load

    A dependency that can't load raises out of `BaseEngine(...)`, after the scope was closed again.

    Attributes:
        LAYERS: The layer classes around every exec, outermost first. They run between the two built-in groups.
        NEEDS: The dependencies for the whole run, loaded in this order, each after its own `DEPENDS_ON`.
        values: The values to provide by name before anything loads, as the `NEEDS` may take them.
        OUTER_LAYERS: The built-in layers around `LAYERS`.
        INNER_LAYERS: The built-in layers inside `LAYERS`, closest to the run.
        LOGIC_HANDLER: The class that checks an exec before it runs.
        FLOW_HANDLER: The class that runs flows.
        LAYER_HANDLER: The class that builds the layers.
        ERROR_HANDLER: The class that decides what happens after an error.
        EXEC_TYPES: The method that runs each kind of exec, by its class. The engine has a method of that name; a
            layer without one only uses its `wrap_run()`. The closest class of an exec wins, so the order doesn't
            matter.
    """

    LAYERS:tuple[type[Layer], ...] = ()
    NEEDS:tuple[type[Dependency], ...] = ()
    # not in the repr: a value may be a secret
    values:dict[str, Any] = field(default_factory=dict, repr=False)
    # ClassVar, so they are no fields: a subclass sets them
    OUTER_LAYERS: ClassVar[tuple[type[Layer], ...]] = (ErrorLayer,)
    INNER_LAYERS: ClassVar[tuple[type[Layer], ...]] = (TimingLayer,)
    LOGIC_HANDLER: ClassVar[type[LogicHandler]] = LogicHandler
    FLOW_HANDLER: ClassVar[type[FlowHandler]] = FlowHandler
    LAYER_HANDLER: ClassVar[type[LayerHandler]] = LayerHandler
    ERROR_HANDLER: ClassVar[type[ErrorHandler]] = ErrorHandler

    EXEC_TYPES: ClassVar[dict[type[Exec], str]] = {
        Flow: "run_flow",
        Exec: "run_exec",
        Check: "run_check",
    }

    def __post_init__(self) -> None:
        self.scope = DependencyScope()
        try:
            # opens the injection store too; the scope owns it, so closing the scope closes it
            self.scope.provide(scope=self.scope, **self.values)
            layer_needs = (need for layer in self.layers for need in layer.NEEDS)
            for need in (*self.NEEDS, *layer_needs):
                # one by one: a single load_all() would only keep the order of DEPENDS_ON, not the one given here
                self.scope.load_all((need,))
        except BaseException:
            # without an engine nobody could close the scope, and the injection store would stay open
            self.scope.close()
            raise
        self.logic_handler = self.LOGIC_HANDLER()
        self.flow_handler = self.FLOW_HANDLER()
        self.layer_handler = self.LAYER_HANDLER(self.layers)
        self.error_handler = self.ERROR_HANDLER()

    @property
    def layers(self) -> tuple[type[Layer], ...]:
        """All layer classes, the built-in ones included, outermost first."""
        return *self.OUTER_LAYERS, *self.LAYERS, *self.INNER_LAYERS

    def return_exec_type(self, unknown_exec:Flow | Exec) -> type[Exec]:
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

    def start(self, start_exec:Flow | Exec) -> ExecResult | MultiResult:
        """Returns the result of `start_exec`, run after it was checked and all its `needs()` were loaded.

        For a whole phase of a run; `run()` is for each step inside it and loads nothing.

        Raises:
            UnknownExecType: If the exec matches no entry of `EXEC_TYPES`.
        """
        exec_type = self.return_exec_type(start_exec)

        # Raises if logic does not match
        self.logic_handler.verify_exec_logic(exec_type, start_exec)

        # the NEEDS of every nested step, then their DEPENDS_ON chains; what the scope already has is skipped
        self.scope.load_all(start_exec.needs())

        return self.run(start_exec)

    def run(self, _exec:Exec, depth:int=0) -> ExecResult | MultiResult:
        """Returns the result of `_exec`, run through the layers by the method that `EXEC_TYPES` names for it.

        Args:
            depth: How many flows the exec is nested in.
        """
        exec_type = self.return_exec_type(_exec)
        name = self.EXEC_TYPES[exec_type]

        func, stacks = self.layer_handler.build_layers(getattr(self, name), name)
        exec_info = ExecInfo(self, self.scope, _exec, exec_type, isinstance(_exec, Flow), depth, stacks)

        return func(exec_info)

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
        ExecEvent.record(exec_info)
        try:
            # Start with the injected args
            result = inject_args(_exec.run)()

            # save the new outputs
            new_vars = _exec.named_outputs(result)
            engine.scope.provide(**new_vars)
            ExecEvent.set(provided=list(new_vars))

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
        ExecEvent.record(exec_info)
        ExecEvent.set(warn=_exec.warn)

        try:
            # Start with the injected args
            result = inject_args(_exec.run)()
            if not _exec.succeeded(result):
                return ExecResult.warning(name) if _exec.warn else ExecResult.failed(name)

            # save the new outputs
            new_vars = _exec.named_outputs(result)
            engine.scope.provide(**new_vars)
            ExecEvent.set(provided=list(new_vars))
            return ExecResult.success(name)
        except CheckFailed as check_failed:
            reason = str(check_failed)
            return ExecResult.warning(name, reason) if _exec.warn else ExecResult.failed(name, reason)
        except Exception as ex:
            return ExecResult.from_exception(name, ex)
