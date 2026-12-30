from datetime import timedelta
from time import sleep

import pytest

from execflow.core import FunctionCheck, FunctionExec, Sequence
from execflow.core.engine import BaseEngine, ErrorLayer, Layer, TimingLayer


def broken():
    raise RuntimeError("broken")


def run(_exec, **options):
    engine = BaseEngine(**options)
    with engine.scope:
        return engine.run(_exec)


@pytest.mark.parametrize("_exec, ok", [
    (FunctionExec(lambda: 1), True), (FunctionExec(broken), False),
    (FunctionCheck(lambda: True), True), (FunctionCheck(lambda: False), False),
    (Sequence("empty", ()), True),
])
def test_every_kind_of_result_is_timed(_exec, ok):
    result = run(_exec)

    assert result.ok is ok
    assert result.duration_ms >= 0
    assert result.started_at.utcoffset() == timedelta(0)


def test_a_flow_covers_its_steps_and_keeps_its_status():
    result = run(Sequence("deploy", (FunctionExec(lambda: sleep(0.01)), FunctionExec(broken))))

    assert result.steps[0].duration_ms >= 10
    assert result.duration_ms >= sum(step.duration_ms for step in result.steps)
    assert result.started_at <= result.steps[0].started_at <= result.steps[1].started_at
    assert str(result.status) == "failed"


def test_other_layers_see_the_time_but_are_not_measured():
    seen = []

    class Slow(Layer):
        def wrap_run(self, get_result, exec_info):
            result = super().wrap_run(get_result, exec_info)
            sleep(0.05)
            seen.append(result.duration_ms)
            return result

    result = run(FunctionExec(lambda: 1), LAYERS=(Slow,))

    assert seen == [result.duration_ms]
    assert result.duration_ms < 50


def test_built_in_layers_are_around_the_others_outermost_first():
    seen = []

    class Note(Layer):
        def wrap_run(self, get_result, exec_info):
            seen.extend(type(layer) for layer in exec_info.stacks)
            return super().wrap_run(get_result, exec_info)

    run(FunctionExec(lambda: 1), LAYERS=(Note,))

    assert seen == [ErrorLayer, Note, TimingLayer]


def test_an_engine_can_leave_the_built_in_layers_out():
    class BareEngine(BaseEngine):
        OUTER_LAYERS = INNER_LAYERS = ()

    engine = BareEngine()
    with engine.scope:
        assert engine.run(FunctionExec(lambda: 1)).duration_ms is None


def test_error_of_a_layer_goes_on_through_the_error_layer():
    class Broken(Layer):
        def wrap_run(self, get_result, exec_info):
            raise RuntimeError("layer broken")

    with pytest.raises(RuntimeError, match="layer broken"):
        run(FunctionExec(lambda: 1), LAYERS=(Broken,))


def test_wrap_run_also_runs_when_run_exec_calls_get_result_directly():
    seen = []

    class Both(Layer):
        def wrap_run(self, get_result, exec_info):
            seen.append("wrap_run")
            return get_result(exec_info)

        def run_exec(self, exec_info):
            seen.append("run_exec")
            return self.get_result(exec_info)

    assert run(FunctionExec(lambda: 1), LAYERS=(Both,)).ok
    assert seen == ["run_exec", "wrap_run"]
