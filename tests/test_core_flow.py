from dataclasses import dataclass

import pytest
from execflow import FunctionExec as OldFunctionExec
from execflow.core import Exec, Flow, FunctionExec, Group, Sequence


@dataclass(frozen=True)
class Result:
    ok: bool


@dataclass(frozen=True)
class Build(Exec):
    output = "image"

    tag: str = "web:1"

    def run(self, registry):
        return f"{registry}/{self.tag}"


@dataclass(frozen=True)
class Push(Exec):

    def run(self, image): ...


@dataclass(frozen=True)
class Scan(Exec):

    def run(self, image=None): ...


@dataclass(frozen=True)
class Step(Exec):
    name: str

    @property
    def exec_name(self):
        return self.name

    def run(self): ...


A, B, C, D = (Step(name) for name in "abcd")


def drive(flow, failed=(), last_first=False):
    """Runs `flow` without an engine: returns the names in the order they started, and whether the flow is ok."""
    steps, started, running = flow.flow(), [], []
    try:
        new = next(steps)
        while True:
            started += [step.exec_name for step in new]
            running += new
            step = running.pop(-1 if last_first else 0)
            new = steps.send((step, Result(step.exec_name not in failed)))
    except StopIteration as stop:
        assert not running
        return started, stop.value


def test_the_name_is_the_class_name_by_default():
    assert Sequence("deploy").exec_name == "deploy"
    assert Sequence().exec_name == "Sequence"


def test_a_flow_has_no_work_of_its_own():
    with pytest.raises(NotImplementedError, match="deploy is a flow, only an engine can run it"):
        Sequence("deploy").run()
    with pytest.raises(NotImplementedError, match=r"Flow doesn't define flow\(\)"):
        Flow().flow()


@pytest.mark.parametrize("attr", ["body", "on_verify", "on_teardown"])
def test_steps_must_be_a_tuple_of_core_execs(attr):
    with pytest.raises(TypeError, match=f"{attr} of deploy must be a tuple"):
        Sequence("deploy", **{attr: A})
    with pytest.raises(TypeError, match=f"{attr} of deploy must hold execs from execflow.core"):
        Sequence("deploy", **{attr: (OldFunctionExec,)})


def test_flows_are_hashable_and_compare_by_their_fields():
    group = Group("g", (A, B), after={"b": "a"})
    assert group == Group("g", (A, B), after={"b": "a"})
    assert hash(group) == hash(Group("g", (A, B), after={"b": "a"}))
    assert group != Group("g", (A, B))


def test_an_empty_flow_is_ok():
    assert drive(Sequence()) == ([], True)
    assert drive(Group()) == ([], True)


def test_a_sequence_runs_one_step_at_a_time():
    steps = Sequence(body=(A, B)).flow()
    assert next(steps) == (A,)
    assert steps.send((A, Result(True))) == (B,)


def test_a_sequence_stops_at_the_first_failure():
    assert drive(Sequence(body=(A, B, C))) == (["a", "b", "c"], True)
    assert drive(Sequence(body=(A, B, C)), failed="b") == (["a", "b"], False)


def test_a_group_starts_independent_steps_together():
    assert next(Group(body=(A, B, C), after={"c": "a"}).flow()) == (A, B)


def test_a_group_step_doesnt_wait_for_steps_it_doesnt_depend_on():
    steps = Group(body=(A, B, C), after={"c": "b"}).flow()
    assert next(steps) == (A, B)
    assert steps.send((B, Result(True))) == (C,)
    assert steps.send((C, Result(True))) == ()
    with pytest.raises(StopIteration) as stop:
        steps.send((A, Result(True)))
    assert stop.value.value is True


@pytest.mark.parametrize("last_first", [False, True])
def test_a_group_leaves_out_only_what_depends_on_the_failure(last_first):
    group = Group(body=(A, B, C, D), after={"b": ("a",), "c": ("b",)})
    started, ok = drive(group, failed="a", last_first=last_first)
    assert (started, ok) == (["a", "d"], False)


def test_a_group_step_needs_all_its_dependencies():
    group = Group(body=(A, B, C), after={"c": ("a", "b")})
    assert drive(group) == (["a", "b", "c"], True)
    assert drive(group, failed="b") == (["a", "b"], False)


def test_a_group_orders_by_inputs_and_outputs():
    assert drive(Group(body=(Push(), Build()))) == (["Build", "Push"], True)


def test_a_group_step_waits_for_an_optional_input_too():
    assert drive(Group(body=(Scan(), Build()))) == (["Build", "Scan"], True)
    assert drive(Group(body=(Scan(),))) == (["Scan"], True)


def test_a_group_orders_nested_flows_by_their_inputs_and_outputs():
    build = Sequence("build", (Build(),))
    push = Sequence("push", (A,), on_teardown=(Push(),))
    assert drive(Group(body=(push, build))) == (["build", "push"], True)


def test_a_group_runs_equal_and_repeated_steps():
    assert drive(Group(body=(A, A, Step("a")))) == (["a", "a", "a"], True)


def test_a_group_rejects_steps_that_wait_for_each_other():
    with pytest.raises(ValueError, match="steps of g wait for each other: (a -> b -> a|b -> a -> b)"):
        Group("g", (A, B), after={"a": "b", "b": "a"})
    with pytest.raises(ValueError, match="wait for each other: a -> a"):
        Group("g", (A,), after={"a": "a"})


def test_a_group_rejects_unknown_and_ambiguous_names_in_after():
    with pytest.raises(ValueError, match="exactly one step called 'x', found 0"):
        Group(body=(A,), after={"a": "x"})
    with pytest.raises(ValueError, match="exactly one step called 'a', found 2"):
        Group(body=(A, A, B), after={"b": "a"})


def test_a_group_rejects_two_steps_with_the_same_output():
    with pytest.raises(ValueError, match="both provide 'image'"):
        Group(body=(Build("web:1"), Build("web:2")))


def test_inputs_are_what_no_earlier_step_provides():
    assert Sequence(body=(Build(), Push())).inputs() == ("registry",)
    assert Sequence(body=(Push(), Build())).inputs() == ("image", "registry")
    assert Group(body=(Push(), Build())).inputs() == ("registry",)


def test_inputs_can_include_the_optional_ones():
    assert Sequence(body=(Scan(),)).inputs() == ()
    assert Sequence(body=(Scan(),)).inputs(optional=True) == ("image",)
    assert FunctionExec(Scan().run).inputs(optional=True) == ("image",)


def test_inputs_include_those_of_the_hooks():
    assert Sequence(body=(Build(),), on_verify=(Scan(),), on_teardown=(Push(),)).inputs() == ("registry",)
    assert Sequence(body=(A,), on_verify=(Push(),)).inputs() == ("image",)
    assert Sequence(body=(A,), on_teardown=(Push(),)).inputs() == ("image",)


def test_a_flow_collects_the_outputs_of_its_steps():
    inspect = FunctionExec(lambda image: {"digest": "ab", "size": 1}, output=("digest", "size"))
    nested = Sequence(body=(Group(body=(Build(), A)), inspect))
    assert nested.outputs() == ("image", "digest", "size")
    assert Sequence(body=(A,)).outputs() == ()


def test_a_later_step_of_a_sequence_may_provide_the_same_output():
    assert Sequence(body=(Build("web:1"), Build("web:2"))).outputs() == ("image",)


def test_the_outputs_of_the_hooks_stay_inside():
    assert Sequence(body=(A,), on_verify=(Build(),), on_teardown=(Build(),)).outputs() == ()


def test_a_flow_takes_its_collected_values_as_a_dict():
    assert Sequence(body=(Build(),)).named_outputs({"image": "web:1"}) == {"image": "web:1"}


def test_a_group_rejects_nested_flows_with_the_same_output():
    with pytest.raises(ValueError, match="web and api in g both provide 'image'"):
        Group("g", (Sequence("web", (Build("web:1"),)), Sequence("api", (Build("api:1"),))))


def test_dump_holds_the_steps_with_their_own_fields():
    flow = Group("deploy", (Sequence("build", (Build("web:2"),)), A), on_verify=(B,), after={"a": ("build",)})
    dump = flow.dump()
    assert (dump["exec"], dump["exec_name"]) == ("execflow.core.flow.Group", "deploy")
    assert dump["after"] == {"a": ["build"]}
    assert dump["on_verify"] == [B.dump()]
    build, a = dump["body"]
    assert build["exec_name"] == "build"
    assert build["body"] == [Build("web:2").dump()]
    assert a == A.dump()
