"""The engine that runs execs through a stack of layers and turns their errors into results."""

from .dependency import Dependency, DependencyScope, InjectionDependency
from .inject import InjectionSystem, inject_args
from .exec import Exec
from .function import FunctionExec
from .flow import Flow, Group, Sequence
from .error import UnknownExecType
from typing import Callable, ClassVar
from dataclasses import dataclass
from wide_events import log_event
from wide_events.results import BaseResult, ExecResult, MultiResult, Status
from wide_events.results import StatusCount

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
    """

    engine: "BaseEngine"
    scope: DependencyScope
    _exec: Flow | Exec
    exec_type: type
    is_flow: bool
    depth:int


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

    def load_dependencies(self):
        return

class FlowHandler:
    """Drives the steps of a flow through the engine, with its hooks, and builds the result of the flow::

        Sequence("deploy", (Build(), Push()), on_verify=(Check(),), on_teardown=(Clean(),))

        all ok       -> deploy ok:     [Build ok, Push ok, verify: [Check ok], teardown: [Clean ok]]
        Build failed -> deploy failed: [Build failed, Push skipped, teardown: [Clean ok]]
    """

    def handle_flow(self, exec_info:ExecInfo) -> MultiResult:
        """Returns the result of the flow after its body, `on_verify` and `on_teardown`.

        A failed check or teardown step fails the flow too, but the other checks still run. The teardown also runs
        when the body raises, e.g. on Ctrl-C; the exception then goes on and there is no result.
        """
        flow, engine = exec_info._exec, exec_info.engine
        _results:list[BaseResult] = []
        ok = False
        try:
            ok = self.drive(flow, engine, exec_info, _results)
            if ok and flow.on_verify:
                verify = engine.run(flow.verify_group(), exec_info.depth+1)
                _results.append(verify)
                ok = verify.ok
        finally:
            if flow.on_teardown:
                teardown = self.teardown(flow, engine, exec_info)
                _results.append(teardown)
                ok = ok and teardown.ok
        return self.build_result(flow.exec_name, _results, ok)

    def drive(self, flow:Flow, engine:"BaseEngine", info:ExecInfo, _results:list[BaseResult]) -> bool:
        """Runs the steps that `flow()` yields one by one and returns whether the flow says it is ok.

        Appends the result of each step to `_results`, then a skipped one for each step of the body that never ran.

        Raises:
            RuntimeError: If the flow waits for a step although none is running.
        """
        generator, body = flow.flow(), flow.body

        try:
            next_steps = list(next(generator))
            while next_steps:
                cur_step, next_steps = next_steps[0], next_steps[1:]
                res = engine.run(cur_step, info.depth+1)

                _results.append(res)
                body = self.remove_step(body, cur_step)
                next_steps.extend(generator.send((cur_step, res)))
        except StopIteration as stop:
            _results.extend(ExecResult.skipped(_exec.exec_name) for _exec in body)
            return stop.value
        raise RuntimeError(f"{flow.exec_name} yielded no step to start, but none is running")

    def teardown(self, flow:Flow, engine:"BaseEngine", info:ExecInfo) -> MultiResult:
        """Runs every `on_teardown` step, also after one failed, and returns their result.

        A step is skipped if one of its inputs was never provided, which doesn't fail the teardown.
        """
        _results = []
        for step in flow.on_teardown:
            if all(name in InjectionSystem.get() for name in step.inputs()):
                _results.append(engine.run(step, info.depth+1))
            else:
                _results.append(ExecResult.skipped(step.exec_name))
        return self.build_result("teardown", _results, all(res.outcome != Status.failed for res in _results))

    @staticmethod
    def build_result(name:str, _results:list[BaseResult], ok:bool) -> MultiResult:
        """Returns the result `name` with `_results` as its steps; its status comes from `ok`, not from the counts."""
        result = MultiResult.count(_results, name=name)
        result.set_status(Status.success if ok else Status.failed)
        return result

    @staticmethod
    def remove_step(body:tuple[Exec, ...], _exec:Exec) -> tuple[Exec, ...]:
        """Returns `body` without the first entry that is `_exec`, or `body` itself if there is none."""
        for i, step in enumerate(body):
            # `is`, as two steps can be equal
            if step is _exec:
                return *body[:i], *body[i+1:]
        return body

    @staticmethod
    def is_flow_type(_exec:Exec) -> bool:
        """Returns whether `_exec` is a `Flow`."""
        return isinstance(_exec, Flow)

class ResourceHandler:

    pass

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

    def build_layers(self, func:Callable, layer_function:str):
        """Returns `func` wrapped in the layers, or `func` itself without any."""
        if not self.stacks:
            return func
        for stack in reversed(self.stacks):
            func = getattr(stack(func), layer_function)
        return func

class ErrorHandler:

    pass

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


