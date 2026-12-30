"""Drives the steps of a flow through the engine."""

from typing import TYPE_CHECKING

from wide_events import log_event
from wide_events.results import ExecResult, MultiResult, SingleStatus, Status, StatusCount

from ..exec import Exec
from ..flow import Flow
from ..inject import InjectionSystem
from .events import ExecEvent, FlowEvent
from .info import ExecInfo

if TYPE_CHECKING:
    from .base import BaseEngine


class FlowHandler:
    """Drives the steps of a flow through the engine, with its hooks, and builds the result of the flow::

        Sequence("deploy", (Build(), Push()), on_verify=(Check(),), on_teardown=(Clean(),))

        all ok       -> deploy ok:     [Build ok, Push ok, verify: [Check ok], teardown: [Clean ok]]
        Build failed -> deploy failed: [Build failed, Push skipped, teardown: [Clean ok]]
    """

    @log_event
    def handle_flow(self, exec_info:ExecInfo) -> MultiResult:
        """Returns the result of the flow after its body, `on_verify` and `on_teardown`.

        A failed check or teardown step fails the flow too, but the other checks still run. The teardown also runs
        when the body raises, e.g. on Ctrl-C; the exception then goes on and there is no result.
        """
        flow, engine = exec_info._exec, exec_info.engine
        ExecEvent.record(exec_info)
        FlowEvent.set(steps=[step.exec_name for step in flow.body])
        _results:list[SingleStatus | StatusCount] = []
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

    def drive(self, flow:Flow, engine:"BaseEngine", info:ExecInfo, _results:list[SingleStatus | StatusCount]) -> bool:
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
            FlowEvent.set(skipped=[_exec.exec_name for _exec in body])
            return stop.value
        raise RuntimeError(f"{flow.exec_name} yielded no step to start, but none is running")

    def teardown(self, flow:Flow, engine:"BaseEngine", info:ExecInfo) -> MultiResult:
        """Runs every `on_teardown` step, also after one failed, and returns their result.

        A step is skipped if one of its inputs was never provided, which doesn't fail the teardown.
        """
        _results:list[SingleStatus | StatusCount] = []
        for step in flow.on_teardown:
            missing = [name for name in step.inputs() if name not in InjectionSystem.get()]
            if not missing:
                _results.append(engine.run(step, info.depth+1))
            else:
                FlowEvent.set(missing_inputs={step.exec_name: missing})
                _results.append(ExecResult.skipped(step.exec_name))
        return self.build_result("teardown", _results, all(res.outcome != Status.failed for res in _results))

    @staticmethod
    def build_result(name:str, _results:list[SingleStatus | StatusCount], ok:bool) -> MultiResult:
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
