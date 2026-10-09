from dataclasses import dataclass

import pytest
from execflow import (
    Dependency,
    DependencyScope,
    Exec,
    ExecWorkflow,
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


@dataclass(frozen=True)
class Record(Exec):
    text:str

    def run(self, scope:DependencyScope):
        # the workflow's own dependency and the run's, through the parent scope
        scope.get(StepData)
        scope.get(RunState)
        EVENTS.append(self.text)


@dataclass(frozen=True)
class Fail(Exec):

    def run(self, scope:DependencyScope):
        raise RuntimeError("exec failed")


class RunPipeline(Pipeline):
    RUN_DEPENDENCIES = (RunState,)


@pytest.fixture(autouse=True)
def clear_events():
    EVENTS.clear()


def test_run_dependencies_wrap_the_workflows():
    with RunPipeline() as pipeline:
        assert EVENTS == ["load RunState"]
        with pipeline.plan.new_workflow(ExecWorkflow) as workflow:
            workflow.add_data(StepData).add(Record("first"), Record("second"))
        pipeline.run()
    assert EVENTS == ["load RunState", "load StepData", "first", "second", "exit StepData", "exit RunState"]


def test_failed_exec_is_reraised_and_dependencies_still_exit():
    with pytest.raises(RuntimeError, match="exec failed"), RunPipeline() as pipeline:
        pipeline.plan.new_workflow(ExecWorkflow).add_data(StepData).add(Fail(), Record("never"))
        pipeline.run()
    assert EVENTS == ["load RunState", "load StepData", "exit StepData", "exit RunState"]


def test_workflow_dependencies_are_not_ordered_yet():
    with RunPipeline() as pipeline:
        first = pipeline.plan.new_workflow(ExecWorkflow)
        pipeline.plan.new_workflow(ExecWorkflow).after(first)
        with pytest.raises(NotImplementedError, match="ordering workflows"):
            pipeline.run()


def test_dependencies_include_what_the_execs_need_once():
    workflow = Workflow().add_data(StepData, TerminalDependency).add(PrintResult("a"), PrintResult("b"))
    assert workflow.dependencies() == [StepData, TerminalDependency]


def test_plan_dump_uses_import_paths():
    plan = Plan()
    workflow = plan.new_workflow(FileWorkflow).add_data(TerminalDependency).add(PrintResult("hi"))

    assert plan.dump() == [{
        "workflow": "execflow.workflow.FileWorkflow",
        "id": str(workflow.id),
        "data_dependencies": ["execflow.terminal.TerminalDependency"],
        "connection_dependencies": [],
        "workflow_dependencies": [],
        "execs": [{"exec": "execflow.execs.PrintResult", "content": "hi"}],
    }]
