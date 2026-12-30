import pytest

from execflow.core import FunctionExec, Group, InjectionSystem, LoadArgs, Sequence
from execflow.core.engine import BaseEngine


@pytest.mark.parametrize("values", [
    {"image": "web"}, {"image": "web", "port": 80}, {"image": None}, {"image": {"tag": "1"}}, {"self": 1}, {},
])
def test_values_are_provided_as_they_are(values):
    engine = BaseEngine()
    with engine.scope:
        assert engine.run(LoadArgs(**values)).ok
        stored = InjectionSystem.get()
        assert {name: stored[name] for name in values} == values


@pytest.mark.parametrize("flow, steps", [
    (Sequence, lambda load, use: (load, use)),
    # a group finds the order by the names
    (Group, lambda load, use: (use, load)),
])
def test_later_steps_get_the_values(flow, steps):
    seen = []
    load, use = LoadArgs(image="web", port=80), FunctionExec(lambda image, port: seen.append((image, port)))
    _flow = flow("startup", steps(load, use))

    engine = BaseEngine()
    with engine.scope:
        assert engine.run(_flow).ok

    assert (seen, _flow.inputs(), _flow.outputs()) == ([("web", 80)], (), ("image", "port"))


def test_it_is_hashable_and_dumps_its_values():
    load = LoadArgs(image="web", tags=["a"])

    assert load == LoadArgs(image="web", tags=["a"]) and hash(load) == hash(LoadArgs(image="web", tags=["a"]))
    assert load.dump() == {
        "exec": "execflow.core.load.LoadArgs", "exec_name": "LoadArgs", "values": {"image": "web", "tags": ["a"]}}
