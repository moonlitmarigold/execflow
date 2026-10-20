import pytest
from execflow import (
    Dependency,
    DependencyScope,
    FileWorkflow,
    Pipeline,
    Plan,
    PrintResult,
    TerminalDependency,
    Workflow,
)

EVENTS:list[str] = []


class RunState(Dependency):

    @classmethod
    def load(cls, scope:DependencyScope):
        EVENTS.append("load RunState")
        return cls()

    def exit(self):
        EVENTS.append("exit RunState")


class StepData(Dependency):
    DEPENDS_ON = (RunState,)

    @classmethod
    def load(cls, scope:DependencyScope):
        EVENTS.append("load StepData")
        return cls()

    def exit(self):
        EVENTS.append("exit StepData")


class RunPipeline(Pipeline):
    RUN_DEPENDENCIES = (RunState,)


@pytest.fixture(autouse=True)
def clear_events():
    EVENTS.clear()


def test_run_dependencies_load_on_enter_and_exit_on_leave():
    with RunPipeline() as pipeline:
        assert EVENTS == ["load RunState"]
        assert pipeline.scope.get(RunState)
    assert EVENTS == ["load RunState", "exit RunState"]


def test_run_dependencies_exit_when_the_body_fails():
    with pytest.raises(RuntimeError, match="parse failed"), RunPipeline():
        raise RuntimeError("parse failed")
    assert EVENTS == ["load RunState", "exit RunState"]


def test_dependencies_include_what_the_execs_need_once():
    workflow = Workflow().add_data(StepData, TerminalDependency).add(PrintResult("a"), PrintResult("b"))
    assert workflow.dependencies() == [StepData, TerminalDependency]


def test_plan_dump_uses_import_paths():
    plan = Plan()
    workflow = plan.new_workflow(FileWorkflow).add_data(TerminalDependency).add(PrintResult("hi"))

    assert plan.dump() == [{
        "workflow": "execflow.workflow.workflow.FileWorkflow",
        "id": str(workflow.id),
        "data_dependencies": ["execflow.terminal.TerminalDependency"],
        "connection_dependencies": [],
        "workflow_dependencies": [],
        "full_len": 1,
        "setup": [],
        "exec": [{"exec": "execflow.execs.extra.PrintResult", "exec_name": "PrintResult", "content": "hi"}],
        "verify": [],
        "teardown": [],
    }]


def test_plan_dump_includes_each_exec_dump():
    plan = Plan()
    plan.new_workflow(FileWorkflow).add(PrintResult("hi"))

    assert plan.dump()[0]["exec"] == [PrintResult("hi").dump()]
