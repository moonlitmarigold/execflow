import pytest

from execflow.core.engine import BaseEngine, ExecInfo, Layer
from execflow.core.error import UnknownExecType
from execflow.core.exec import Exec
from execflow.core.flow import Flow, Group, Sequence
from execflow.core.function import FunctionExec
from pytest import fixture
from wide_events.results import ExecResult
from wide_events.settings import Settings
from execflow.core.inject import resolve_name

@fixture
def settings():
    Settings(debug_events=True).apply()

class ReturnZero(Exec):

    output = "test"

    def run(self):
        return 0

def test_exec_run(settings):
    engine = BaseEngine()
    with engine.scope:
        info = ExecInfo(engine, engine.scope, ReturnZero(), Exec, False, 0)

        result = engine.run_exec(info)
        assert result.exception is None
        assert resolve_name("test") == 0

        info2 = ExecInfo(engine, engine.scope, FunctionExec(lambda test:2, output="test2"), FunctionExec, False, 0)

        result = engine.run_exec(info2)
        assert result.exception is None
        assert resolve_name("test2") == 2



class CustomLayer(Layer):

    def run_exec(self, exec_info:ExecInfo):
        exec_info.scope.provide(layer=True)
        return self.get_result(exec_info)

def test_layering(settings):
    engine = BaseEngine(LAYERS=(CustomLayer,))
    with engine.scope:
        info = ExecInfo(engine, engine.scope, FunctionExec(lambda test: 2, output="test2"), FunctionExec, False, 0)

        top, _ = engine.layer_handler.build_layers(lambda _:ExecResult.success("test"), "run_exec")

        top.__call__(info)
        assert resolve_name("layer") == True

def test_run(settings):
    engine = BaseEngine(LAYERS=(CustomLayer,))
    with engine.scope:

        engine.run(FunctionExec(lambda layer: 2, output="test2"))

        assert resolve_name("test2") == 2


@pytest.mark.parametrize("_exec, expected", [
    (ReturnZero(), Exec), (FunctionExec(lambda: 1), Exec), (Group("g", ()), Flow), (Sequence("s", ()), Flow),
])
def test_exec_type_is_the_closest_class(_exec, expected):
    engine = BaseEngine()
    with engine.scope:
        assert engine.return_exec_type(_exec) is expected


def test_unknown_exec_type_is_rejected():
    engine = BaseEngine()
    with engine.scope, pytest.raises(UnknownExecType):
        engine.run("build")


def test_engine_and_layers_run_a_new_type_by_its_name():
    class Retry(Exec):
        pass

    class RetryLayer(Layer):
        def run_retry(self, exec_info):
            return "layer", self.get_result(exec_info)

    class RetryEngine(BaseEngine):
        EXEC_TYPES = {Exec: "run_exec", Retry: "run_retry"}

        def run_retry(self, exec_info):
            return ExecResult.success(exec_info.exec_type.__name__)

    engine = RetryEngine(LAYERS=(RetryLayer,))
    with engine.scope:
        layer, result = engine.run(Retry())

    assert (layer, result.name) == ("layer", "Retry")
    # the built-in layers have no run_retry(), so they use wrap_run()
    assert result.duration_ms is not None
