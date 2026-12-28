"""The dependencies of nested flows: collected by `needs()`, loaded by `BaseEngine.start()`."""

from dataclasses import dataclass

import pytest
from execflow.core import Dependency, Exec, FunctionExec, Group, Sequence
from execflow.core.engine import BaseEngine

events = []


class Recorded(Dependency):

    @classmethod
    def load(cls, scope):
        events.append(f"load {cls.__name__}")
        return cls()

    def exit(self):
        events.append(f"exit {type(self).__name__}")


class Config(Recorded): ...


class Repo(Recorded):
    DEPENDS_ON = (Config,)


class Registry(Recorded):
    DEPENDS_ON = (Repo,)


class Mail(Recorded): ...


class Broken(Dependency):

    @classmethod
    def load(cls, scope, never_provided): ...


@dataclass(frozen=True)
class Build(Exec):
    NEEDS = (Repo,)

    def run(self):
        events.append("run")


@dataclass(frozen=True)
class Push(Exec):
    NEEDS = (Repo, Registry)

    def run(self): ...


@pytest.fixture(autouse=True)
def clear_events():
    events.clear()


def notify():
    return FunctionExec(lambda: None, NEEDS=(Mail,))


def test_needs_of_a_single_exec():
    assert Build().needs() == (Repo,)
    assert notify().needs() == (Mail,)
    assert FunctionExec(lambda: None).needs() == ()


def test_needs_come_from_every_level_and_hook_once():
    inner = Group("inner", (Push(),), on_teardown=(notify(),))
    assert Sequence("outer", (Build(), Sequence("middle", (inner,)))).needs() == (Repo, Registry, Mail)
    assert Sequence("outer", (), on_verify=(inner,)).needs() == (Repo, Registry, Mail)


def test_a_flow_can_have_needs_of_its_own():
    class Deploy(Sequence):
        NEEDS = (Mail,)

    assert Deploy("deploy", (Build(),)).needs() == (Mail, Repo)


def test_start_loads_nested_needs_with_their_prerequisites_first():
    engine = BaseEngine()
    with engine.scope:
        engine.start(Sequence("outer", (Group("inner", (Push(),)),), on_teardown=(notify(),)))
        loads = [event for event in events if event.startswith("load")]
        assert sorted(loads) == ["load Config", "load Mail", "load Registry", "load Repo"]
        assert loads.index("load Config") < loads.index("load Repo") < loads.index("load Registry")
    exits = [event for event in events if event.startswith("exit")]
    assert exits == [event.replace("load", "exit") for event in reversed(loads)]


def test_a_second_start_skips_what_the_first_loaded():
    engine = BaseEngine()
    with engine.scope:
        engine.start(Build())
        repo = engine.scope.get(Repo)
        engine.start(Push())
        assert engine.scope.get(Repo) is repo
        assert events.count("load Repo") == 1


def test_a_need_that_cannot_load_stops_before_any_exec_runs():
    engine = BaseEngine()
    with engine.scope:
        with pytest.raises(LookupError, match="never_provided"):
            engine.start(Sequence("outer", (Build(), FunctionExec(lambda: None, NEEDS=(Broken,)))))
        assert "run" not in events
