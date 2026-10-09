from contextvars import ContextVar
from graphlib import CycleError

import pytest
from execflow import ContextVarDependency, Dependency, DependencyScope

EVENTS:list[str] = []


class TrackedInfo(Dependency):

    @classmethod
    def load(cls, scope:DependencyScope):
        EVENTS.append(f"load {cls.__name__}")
        return cls()

    def exit(self):
        EVENTS.append(f"exit {type(self).__name__}")


class InfoSession(TrackedInfo): ...


class InfoRepo(TrackedInfo):
    DEPENDS_ON = (InfoSession,)

    @classmethod
    def load(cls, scope:DependencyScope):
        assert isinstance(scope.get(InfoSession), InfoSession)
        return super().load(scope)


class InfoConnection(TrackedInfo):
    DEPENDS_ON = (InfoSession,)


@pytest.fixture(autouse=True)
def clear_events():
    EVENTS.clear()


def test_loads_dependencies_first_and_exits_in_reverse():
    with DependencyScope() as scope:
        scope.load_all([InfoRepo, InfoConnection])
        assert EVENTS[0] == "load InfoSession"
        assert sorted(EVENTS[1:]) == ["load InfoConnection", "load InfoRepo"]
        assert isinstance(scope.InfoRepo, InfoRepo)

    loads = [event.removeprefix("load ") for event in EVENTS if event.startswith("load")]
    exits = [event.removeprefix("exit ") for event in EVENTS if event.startswith("exit")]
    assert exits == loads[::-1]


def test_exits_when_an_exec_fails():
    with pytest.raises(RuntimeError), DependencyScope() as scope:
        scope.load_all([InfoSession])
        raise RuntimeError("exec failed")
    assert EVENTS == ["load InfoSession", "exit InfoSession"]


def test_child_scope_reads_the_parent_and_exits_only_its_own():
    with DependencyScope() as run:
        run.load_all([InfoSession])
        with DependencyScope(parent=run) as workflow:
            workflow.load_all([InfoRepo])
            assert workflow.InfoSession is run.get(InfoSession)
        assert EVENTS == ["load InfoSession", "load InfoRepo", "exit InfoRepo"]
    assert EVENTS[-1] == "exit InfoSession"


def test_unloaded_dependency_raises():
    with DependencyScope() as scope:
        with pytest.raises(AttributeError, match="'InfoRepo' is not loaded"):
            _ = scope.InfoRepo
        with pytest.raises(LookupError, match="InfoRepo is not loaded"):
            scope.get(InfoRepo)


def test_independent_dependencies_keep_their_declared_order():
    class First(TrackedInfo): ...

    class Second(TrackedInfo): ...

    with DependencyScope() as scope:
        assert scope.resolve([First, Second]) == [First, Second]
        assert scope.resolve([Second, First]) == [Second, First]


def test_load_needs_depends_on_first():
    with DependencyScope() as scope, pytest.raises(LookupError, match=r"InfoRepo needs \['InfoSession'\]"):
        scope.load(InfoRepo)


def test_cycle_raises():
    class CycleA(TrackedInfo): ...

    class CycleB(TrackedInfo):
        DEPENDS_ON = (CycleA,)

    CycleA.DEPENDS_ON = (CycleB,)

    with DependencyScope() as scope, pytest.raises(CycleError):
        scope.load_all([CycleA])


def test_duplicate_import_path_raises():
    with pytest.raises(ValueError, match=r"test_dependency\.InfoSession' is already registered"):
        type("InfoSession", (TrackedInfo,), {})


def test_two_dependencies_with_one_name_raise():
    elsewhere = type("InfoSession", (TrackedInfo,), {"__module__": "elsewhere"})
    with DependencyScope() as scope:
        scope.load(InfoSession)
        with pytest.raises(ValueError, match="are both called 'InfoSession'"):
            scope.load(elsewhere)


_flag:ContextVar[str] = ContextVar("execflow.test.flag")


class FlagDependency(ContextVarDependency):
    var = _flag

    @classmethod
    def create(cls, scope:DependencyScope):
        return "set"


def test_context_var_is_set_only_while_loaded():
    with pytest.raises(LookupError, match="FlagDependency is not loaded"):
        FlagDependency.current()
    with DependencyScope() as scope:
        scope.load(FlagDependency)
        assert FlagDependency.current() == "set"
    with pytest.raises(LookupError):
        FlagDependency.current()
