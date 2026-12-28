from datetime import datetime

from execflow import DependencyScope, ExecWorkflow, FunctionExec, Vars
from execflow.results import Status
from execflow.runtime.sync import SyncWorkflowRuntime
from termlog import ProgressDisplay


class Steps:

    @staticmethod
    def ok(scope: DependencyScope, vars: Vars):
        pass

    @staticmethod
    def boom(scope: DependencyScope, vars: Vars):
        raise RuntimeError("boom")


def run(workflow: ExecWorkflow):
    plan = workflow.workflow_plan
    with DependencyScope() as scope, ProgressDisplay() as display:
        result, _ = SyncWorkflowRuntime(plan, display.add(str(plan.id), plan.full_len), scope, Vars()).result
    return result


def test_result_keeps_the_plan_and_timing():
    workflow = ExecWorkflow().add(FunctionExec(Steps, "ok"))
    result = run(workflow)

    print(result)

    assert result.workflow_plan.id == workflow.id
    assert result.started_at.tzinfo is not None
    assert result.duration_ms >= 0


def test_dump_has_the_workflow_id_type_ok_and_timing():
    workflow = ExecWorkflow().add(FunctionExec(Steps, "ok"))
    dump = run(workflow).dump()

    assert dump["workflow_id"] == str(workflow.id)
    assert dump["workflow"] == "execflow.workflow.workflow.ExecWorkflow"
    assert dump["ok"] is True
    assert datetime.fromisoformat(dump["started_at"]) is not None
    assert isinstance(dump["duration_ms"], float)


def test_dump_is_not_ok_when_an_exec_fails():
    dump = run(ExecWorkflow().add(FunctionExec(Steps, "boom"))).dump()

    assert dump["ok"] is False
    assert dump["exec_results"][0]["exception"] == "RuntimeError"


def test_execs_are_skipped_when_setup_fails():
    setup = ExecWorkflow().add(FunctionExec(Steps, "boom"))
    workflow = ExecWorkflow(pre_exec=[setup]).add(FunctionExec(Steps, "ok"))
    result = run(workflow)

    assert result.setup_results[0].ok is False
    assert [r.status for r in result.exec_results] == [Status.skipped]
    assert result.setup_results[0].workflow_plan.id == setup.id
