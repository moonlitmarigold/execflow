from dataclasses import dataclass

import pytest

from execflow.core import Check, CheckFailed, Exec, FunctionCheck, FunctionExec, InjectionSystem, Sequence
from execflow.core.engine import BaseEngine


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
    (False, "failed"), (None, "failed"), (0, "failed"), ([], "failed"),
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


def test_check_gets_injected_arguments():
    assert run(HasTag(":1"), image="web:1").ok
    assert not run(HasTag(":2"), image="web:1").ok


def test_function_check_keeps_the_planned_arguments():
    check = FunctionCheck(is_web, {"name": "api"})

    assert check.inputs() == ("image",)
    assert not run(check, image="web:1", name="web").ok


@pytest.mark.parametrize("value, provided", [
    ("web:1", True), ("", False),
])
def test_only_a_passed_check_provides_its_output(value, provided):
    engine = BaseEngine()
    with engine.scope:
        engine.run(FunctionCheck(lambda: value, output="image"))
        assert ("image" in InjectionSystem.get()) is provided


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


@pytest.mark.parametrize("warn, status", [(False, "failed"), (True, "warning")])
def test_warn_turns_a_falsy_return_and_check_failed_into_a_warning(warn, status):
    def full():
        raise CheckFailed("disk is 95% full")

    falsy = run(FunctionCheck(lambda: False, warn=warn))
    raised = run(FunctionCheck(full, warn=warn))

    assert (str(falsy.status), falsy.message) == (status, None)
    assert (str(raised.status), raised.message, raised.exception) == (status, "disk is 95% full", None)


def test_warn_does_not_hide_an_unexpected_exception():
    def broken():
        raise RuntimeError("broken")

    result = run(FunctionCheck(broken, warn=True))

    assert (str(result.status), result.exception) == ("failed", "RuntimeError")
