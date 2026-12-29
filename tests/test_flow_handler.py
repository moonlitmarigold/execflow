from dataclasses import dataclass

import pytest
from wide_events.results import MultiResult

from execflow.core.engine import BaseEngine, Layer
from execflow.core.exec import Exec
from execflow.core.flow import Flow, Group, Sequence

ran = []


@pytest.fixture(autouse=True)
def clear_ran():
    ran.clear()


@dataclass(frozen=True)
class Step(Exec):
    """Notes that it ran, then raises `error` if it has one."""

    name: str
    error: BaseException | None = None

    @property
    def exec_name(self):
        return self.name

    def run(self):
        ran.append(self.name)
        if self.error:
            raise self.error


class Build(Step):
    output = "image"

    def run(self):
        super().run()
        return "web:1"


class UseImage(Step):

    def run(self, image):
        super().run()


def fail(name, cls=Step):
    return cls(name, RuntimeError("broken"))


def run(flow, **engine):
    engine = BaseEngine(**engine)
    with engine.scope:
        return engine.run(flow)


def tree(result):
    """`(name, status)`, and for a combined result also its steps."""
    if isinstance(result, MultiResult):
        return result.name, str(result.status), [tree(step) for step in result.steps]
    return result.name, str(result.status)


def test_flow_runs_body_then_verify_then_teardown():
    result = run(Sequence("deploy", (Build("build"), UseImage("push")), on_verify=(Step("check"),),
                          on_teardown=(UseImage("clean"),)))

    assert ran == ["build", "push", "check", "clean"]
    assert tree(result) == ("deploy", "success", [
        ("build", "success"), ("push", "success"),
        ("verify", "success", [("check", "success")]),
        ("teardown", "success", [("clean", "success")]),
    ])


def test_failed_body_skips_the_rest_and_verify_but_not_the_teardown():
    result = run(Sequence("deploy", (fail("build", Build), UseImage("push"), Step("restart")),
                          on_verify=(Step("check"),), on_teardown=(UseImage("clean"), Step("notify"))))

    assert ran == ["build", "notify"]
    # clean has no image to use, which is no failure of the teardown
    assert tree(result) == ("deploy", "failed", [
        ("build", "failed"), ("push", "skipped"), ("restart", "skipped"),
        ("teardown", "success", [("clean", "skipped"), ("notify", "success")]),
    ])


def test_failed_check_fails_the_flow_but_not_the_other_checks():
    result = run(Sequence("deploy", (Step("build"),), on_verify=(fail("check"), Step("check2")),
                          on_teardown=(Step("clean"),)))

    assert ran == ["build", "check", "check2", "clean"]
    assert tree(result) == ("deploy", "failed", [
        ("build", "success"),
        ("verify", "failed", [("check", "failed"), ("check2", "success")]),
        ("teardown", "success", [("clean", "success")]),
    ])


def test_failed_check_skips_only_the_checks_that_need_its_output():
    result = run(Sequence("deploy", (Step("body"),),
                          on_verify=(fail("build", Build), UseImage("push"), Step("lint"))))

    assert tree(result.step("verify")) == ("verify", "failed", [
        ("build", "failed"), ("lint", "success"), ("push", "skipped"),
    ])


def test_checks_that_provide_the_same_output_are_rejected_when_planning():
    with pytest.raises(ValueError, match="both provide 'image'"):
        Sequence("deploy", (Step("body"),), on_verify=(Build("a"), Build("b")))


def test_failed_teardown_step_fails_the_flow_but_not_the_other_teardown_steps():
    result = run(Sequence("deploy", (Step("build"),), on_teardown=(fail("clean"), Step("notify"))))

    assert ran == ["build", "clean", "notify"]
    assert (result.ok, result.step("teardown").ok) == (False, False)


def test_teardown_runs_on_ctrl_c_and_the_interrupt_goes_on():
    with pytest.raises(KeyboardInterrupt):
        run(Sequence("deploy", (Step("build", KeyboardInterrupt()), Step("push")), on_teardown=(Step("clean"),)))

    assert ran == ["build", "clean"]


def test_nested_group_runs_independent_steps_and_reports_only_the_dependent_one_as_skipped():
    group = Group("images", (fail("build", Build), UseImage("push"), Step("lint")), on_teardown=(Step("clean"),))
    result = run(Sequence("deploy", (group, Step("restart"))))

    assert ran == ["build", "lint", "clean"]
    assert tree(result) == ("deploy", "failed", [
        ("images", "failed", [
            ("build", "failed"), ("lint", "success"), ("push", "skipped"),
            ("teardown", "success", [("clean", "success")]),
        ]),
        ("restart", "skipped"),
    ])


def test_equal_steps_are_reported_one_by_one():
    result = run(Sequence("retry", (Step("ping"), fail("break"), Step("ping"))))

    assert [tree(step) for step in result.steps] == [("ping", "success"), ("break", "failed"), ("ping", "skipped")]


def test_status_comes_from_the_flow_not_from_the_counts():
    @dataclass(frozen=True)
    class AnyOk(Flow):
        def flow(self):
            ok = False
            for step in self.body:
                _, result = yield (step,)
                ok = ok or result.ok
            return ok

    result = run(AnyOk("retry", (fail("first"), Step("second"))))

    assert (result.ok, result.failed) == (True, 1)


def test_empty_flow_is_ok():
    assert tree(run(Sequence("nothing"))) == ("nothing", "success", [])


def test_flow_that_waits_for_nothing_raises():
    @dataclass(frozen=True)
    class Stuck(Flow):
        def flow(self):
            yield ()
            return True

    with pytest.raises(RuntimeError, match="stuck yielded no step"):
        run(Stuck("stuck"))


def test_layers_get_flows_and_execs_with_their_depth():
    seen = []

    class Note(Layer):
        def run_exec(self, exec_info):
            seen.append(("exec", exec_info._exec.exec_name, exec_info.depth))
            return super().run_exec(exec_info)

        def run_flow(self, exec_info):
            seen.append(("flow", exec_info._exec.exec_name, exec_info.depth))
            return super().run_flow(exec_info)

    run(Sequence("outer", (Group("inner", (Step("build"),)),), on_verify=(Step("check"),)), LAYERS=(Note,))

    assert seen == [("flow", "outer", 0), ("flow", "inner", 1), ("exec", "build", 2), ("flow", "verify", 1),
                    ("exec", "check", 2)]
