import pytest

from execflow.core.dependency import Dependency
from execflow.core.engine import BaseEngine, Layer
from execflow.core.exec import Exec
from execflow.core.inject import InjectionSystem

events = []


@pytest.fixture(autouse=True)
def clear_events():
    events.clear()


class Noted(Dependency):
    """Notes when it is loaded and exited."""

    @classmethod
    def load(cls, scope):
        events.append(f"load {cls.__name__}")
        return cls()

    def exit(self):
        events.append(f"exit {type(self).__name__}")


class LayerConsole(Noted):
    pass


class LayerReport(Noted):
    DEPENDS_ON = (LayerConsole,)


class StepRepo(Noted):
    pass


class LayerBroken(Dependency):

    @classmethod
    def load(cls, scope, never_provided):
        return cls()


class ReportLayer(Layer):
    NEEDS = (LayerReport,)

    def run_exec(self, exec_info):
        events.append(f"report {type(exec_info.scope.get(LayerReport)).__name__}")
        return super().run_exec(exec_info)


class ConsoleLayer(Layer):
    NEEDS = (LayerConsole,)


class BrokenLayer(Layer):
    NEEDS = (LayerConsole, LayerBroken)


class Pull(Exec):
    NEEDS = (StepRepo,)

    def run(self):
        events.append("run")


def test_needs_of_the_layers_load_once_with_the_engine_and_exit_last():
    engine = BaseEngine(LAYERS=(ReportLayer, ConsoleLayer))
    assert events == ["load LayerConsole", "load LayerReport"]

    with engine.scope:
        engine.start(Pull())
        assert engine.run(Pull()).ok

    assert events[2:] == ["load StepRepo", "report LayerReport", "run",
                          "exit StepRepo", "exit LayerReport", "exit LayerConsole"]


def test_failed_layer_need_closes_the_scope_again():
    with pytest.raises(LookupError, match="never_provided"):
        BaseEngine(LAYERS=(BrokenLayer,))

    assert events == ["load LayerConsole", "exit LayerConsole"]
    assert not InjectionSystem.is_init()
