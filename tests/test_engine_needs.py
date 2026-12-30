"""The dependencies and values that an engine gets for the whole run."""

import pytest

from execflow.core import Dependency, FunctionExec, InjectionSystem
from execflow.core.engine import BaseEngine, Layer

events = []


@pytest.fixture(autouse=True)
def clear_events():
    events.clear()


class Traced(Dependency):

    @classmethod
    def load(cls, scope):
        events.append(f"load {cls.__name__}")
        return cls()

    def exit(self):
        events.append(f"exit {type(self).__name__}")


class BaseConfig(Traced): ...


class BaseLog(Traced):
    DEPENDS_ON = (BaseConfig,)


class AppRepo(Traced): ...


class LayerScreen(Traced): ...


class StepMail(Traced): ...


class TakesUrl(Traced):

    @classmethod
    def load(cls, scope, url):
        events.append(f"load {cls.__name__} {url}")
        return cls()


class ScreenLayer(Layer):
    NEEDS = (LayerScreen,)


def test_needs_load_in_the_given_order_before_those_of_the_layers():
    engine = BaseEngine(LAYERS=(ScreenLayer,), NEEDS=(BaseLog, AppRepo))
    loads = ["load BaseConfig", "load BaseLog", "load AppRepo", "load LayerScreen"]
    assert events == loads

    with engine.scope:
        assert engine.start(FunctionExec(lambda: events.append("run"), NEEDS=(StepMail,))).ok

    assert events[4:] == ["load StepMail", "run", "exit StepMail",
                          *(event.replace("load", "exit") for event in reversed(loads))]


def test_values_reach_the_needs_and_the_execs():
    engine = BaseEngine(NEEDS=(TakesUrl,), values={"url": "git@host"})
    assert events == ["load TakesUrl git@host"]
    assert "git@host" not in repr(engine)

    with engine.scope:
        assert engine.run(FunctionExec(lambda url, scope: events.append((url, scope is engine.scope)))).ok
    assert events[1] == ("git@host", True)


def test_a_need_that_cannot_load_closes_what_was_loaded():
    was_open = InjectionSystem.is_init()
    with pytest.raises(LookupError, match="url"):
        BaseEngine(NEEDS=(AppRepo, TakesUrl))

    assert events == ["load AppRepo", "exit AppRepo"]
    assert InjectionSystem.is_init() is was_open
