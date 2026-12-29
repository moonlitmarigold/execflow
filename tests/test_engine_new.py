from execflow.core.engine import BaseEngine, ExecInfo, Layer
from execflow.core.exec import Exec
from execflow.core.function import FunctionExec
from pytest import fixture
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

        top = engine.layer_handler.build_layers(lambda _:1, "run_exec")

        top.__call__(info)
        assert resolve_name("layer") == True

def test_run(settings):
    engine = BaseEngine(LAYERS=(CustomLayer,))
    with engine.scope:

        engine.run(FunctionExec(lambda layer: 2, output="test2"))

        assert resolve_name("test2") == 2

