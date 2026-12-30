import logging

import pytest
from wide_events import LoggerNames

from execflow.core import FunctionCheck, FunctionExec, Sequence
from execflow.core.engine import BaseEngine


class Recorder(logging.Handler):
    def __init__(self):
        super().__init__()
        self.events = []

    def emit(self, record):
        # the scope logs its dependencies in events of their own
        if "dependency" not in record.event:
            self.events.append(record.event)


@pytest.fixture
def events():
    logger, handler = logging.getLogger(LoggerNames.EVENT_LOGGER), Recorder()
    level = logger.level
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield handler.events
    logger.removeHandler(handler)
    logger.setLevel(level)


def run(_exec, **values):
    engine = BaseEngine()
    with engine.scope:
        engine.scope.provide(**values)
        return engine.run(_exec)


def build():
    return "secret-image"


def push(image):
    raise RuntimeError("broken")


def clean():
    pass


def notify(channel):
    pass


def test_an_exec_logs_what_it_is_and_what_it_provided(events):
    run(FunctionExec(build, output="image"))

    event, = events
    assert event["exec"] == {"name": "build", "type": "Exec", "depth": 0, "provided": ["image"]}
    assert "secret-image" not in str(event)


def test_a_failed_exec_provided_nothing(events):
    run(FunctionExec(push, output="url"), image="web")

    event, = events
    assert "provided" not in event["exec"]
    assert event["injected"] == {"push": ["image"]}


@pytest.mark.parametrize("value, provided", [(True, {"provided": ["healthy"]}), (False, {})])
def test_a_check_logs_warn_and_provides_only_if_it_passed(events, value, provided):
    run(FunctionCheck(lambda: value, output="healthy", warn=True))

    event, = events
    assert event["exec"].pop("name")
    assert event["exec"] == {"type": "Check", "depth": 0, "warn": True, **provided}


def test_a_flow_is_one_event_with_its_steps_nested(events):
    run(Sequence("deploy", (FunctionExec(build, output="image"), FunctionExec(push), FunctionExec(clean))))

    event, = events
    assert event["exec"] == {"name": "deploy", "type": "Flow", "depth": 0}
    assert event["flow"] == {"steps": ["build", "push", "clean"], "skipped": ["clean"]}
    assert [(step["exec"]["name"], step["exec"]["depth"]) for step in event["nested_events"]] == [
        ("build", 1), ("push", 1)]


def test_a_skipped_teardown_step_logs_its_missing_inputs(events):
    run(Sequence("deploy", (), on_teardown=(FunctionExec(notify), FunctionExec(clean))))

    event, = events
    assert event["flow"]["missing_inputs"] == {"notify": ["channel"]}
    assert [step["exec"]["name"] for step in event["nested_events"]] == ["clean"]
