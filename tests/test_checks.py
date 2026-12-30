from logging import warn
from typing import Any

from execflow.core.engine import BaseEngine
from execflow.core.check import Check, FunctionCheck
from execflow.core.error import CheckFailed
from wide_events import Settings
from wide_events.results import ExecResult
from pytest import fixture

@fixture
def settings():
    Settings(debug_events=True).apply()

class PassingCheck(Check):

    def run(self,) -> Any:
        return 1 < 2


class FailingCheck(Check):

    def run(self, ) -> Any:
        raise CheckFailed("1 is not bigger than 2")

class RaisingCheck(Check):

    def run(self, ) -> Any:
        raise ValueError("1")

def test_checks():
    engine = BaseEngine()

    with engine.scope:
        res:ExecResult = engine.run(PassingCheck())
        assert res.status == "success"

        res:ExecResult = engine.run(FailingCheck())
        assert res.status == "failed"

        FailingCheck.warn = True
        res: ExecResult = engine.run(FailingCheck())
        assert res.status == "warning"
        assert res.message == "1 is not bigger than 2"

        res = engine.run(RaisingCheck())
        assert res.status == "failed"
        assert res.exception
