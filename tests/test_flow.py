from typing import Any

from execflow.core.flow import Flow, Group, Sequence, Exec
from execflow.core.function import FunctionExec
from pytest import fixture, raises
from wide_events import Settings
from execflow.core.engine import BaseEngine
from wide_events.results import MultiResult
from wide_events.checks import InlineCheck
from execflow.core.error import OrderingCantResolve

@fixture
def settings():
    Settings(debug_events=True).apply()

class SampleExec(Exec):

    output = "test"

    def run(self,) -> Any:
        return 1

class SampleExec2(Exec):

    output = "test2"

    def run(self,) -> Any:
        return 2

def test_flow():
    engine = BaseEngine()
    g = Group("test", (
        FunctionExec(lambda:1, output="test", ),
        FunctionExec(lambda test: test+1, output="test2")
    ))

    res:MultiResult = engine.run(g)
    assert res.ok
    assert res.steps

    g = Group("test",
              (
                  SampleExec(), SampleExec2(),
              ), after={"SampleExec":("SampleExec2",)},
              on_teardown=(FunctionExec(lambda test: test+1, output="test2"),)
              )

    res = engine.run(g)
    assert res.ok
    print(res.steps)
    print(len(res.steps))
    assert res.steps

    with raises(OrderingCantResolve):
        g = Group("test",
                  (
                      SampleExec(), SampleExec(),
                  ), after={"SampleExec": ("SampleExec",)},
                  on_teardown=(FunctionExec(lambda test: test + 1, output="test2"),)
                  )
        engine.run(g)

