from dataclasses import dataclass

import pytest

from execflow.core import Check, Exec, FunctionCheck, FunctionExec, InjectionSystem, Sequence
from execflow.core.engine import BaseEngine

# strict: these fail as soon as the handler exists, so the mark can't be forgotten
needs_check_handler = pytest.mark.xfail(reason="checks have no handler yet, so nothing calls succeeded()", strict=True)


@dataclass(frozen=True)
class HasTag(Check):
    tag: str

    def run(self, image):
        return image.endswith(self.tag)


def is_web(image, name="web"):
    return image.startswith(name)


def run(_exec, **values):
    engine = BaseEngine()
    with engine.scope:
        engine.scope.provide(**values)
        return engine.run(_exec)


@pytest.mark.parametrize("value, status", [
    (True, "success"), ("text", "success"),
    *(pytest.param(value, "failed", marks=needs_check_handler) for value in (False, None, 0, [])),
])
def test_check_fails_on_a_falsy_return(value, status):
    result = run(FunctionCheck(lambda: value))

    assert (str(result.status), result.exception) == (status, None)


def test_plain_exec_may_return_something_falsy():
    assert run(FunctionExec(lambda: False)).ok


def test_check_that_raises_fails_with_the_exception():
    def broken():
        raise RuntimeError("broken")

    result = run(FunctionCheck(broken))

    assert (str(result.status), result.exception) == ("failed", "RuntimeError")


@needs_check_handler
def test_check_gets_injected_arguments():
    assert run(HasTag(":1"), image="web:1").ok
    assert not run(HasTag(":2"), image="web:1").ok


@needs_check_handler
def test_function_check_keeps_the_planned_arguments():
    check = FunctionCheck(is_web, {"name": "api"})

    assert check.inputs() == ("image",)
    assert not run(check, image="web:1", name="web").ok


@pytest.mark.parametrize("value, provided", [
    ("web:1", True), pytest.param("", False, marks=needs_check_handler),
])
def test_only_a_passed_check_provides_its_output(value, provided):
    engine = BaseEngine()
    with engine.scope:
        engine.run(FunctionCheck(lambda: value, output="image"))
        assert ("image" in InjectionSystem.get()) is provided


@needs_check_handler
def test_failed_check_in_the_body_stops_a_sequence():
    result = run(Sequence("deploy", (HasTag(":2"), FunctionExec(is_web))), image="web:1")

    assert [str(step.status) for step in result.steps] == ["failed", "skipped"]


def test_check_dumps_like_an_exec():
    assert issubclass(FunctionCheck, Exec)
    assert HasTag(":1").dump() == {"exec": f"{__name__}.HasTag", "exec_name": "HasTag", "tag": ":1"}
    assert FunctionCheck(is_web).dump()["func"] == f"{__name__}:is_web"


def test_warn_is_off_unless_the_class_or_the_function_check_sets_it():
    class HasTagOrWarn(HasTag):
        warn = True

    assert (HasTag(":1").warn, HasTagOrWarn(":1").warn) == (False, True)
    assert (FunctionCheck(is_web).warn, FunctionCheck(is_web, warn=True).warn) == (False, True)
    assert FunctionCheck(is_web, warn=True).dump()["warn"] is True
