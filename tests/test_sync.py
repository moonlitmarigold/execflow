from execflow.results import *
from execflow.runtime.sync import *
from execflow.plan import Plan
from execflow import ExecWorkflow
from typing import ClassVar
from execflow.execs import FunctionExec
from termlog import ProgressBar, ProgressDisplay
import json

import pytest

class TestMethods:

    class_var:ClassVar[str] = "class_var"

    @staticmethod
    def working_static(scope, var):
        print("Working static")

    @staticmethod
    def failing_static(scope, var):
        raise NotImplementedError()

    @classmethod
    def working_class_method(cls, scope, var):
        print(cls.class_var)

    @classmethod
    def failing_class_method(cls, scope, var):
        raise NotImplementedError()

    def dependency_method(self):
        pass

def _print(data:dict):
    print(json.dumps(data, indent=4))


def test_sync_workflow():

    plan = Plan()

    with plan.new_workflow(ExecWorkflow) as w1:
        w1.add(FunctionExec(TestMethods, "working_static"))
    with plan.new_workflow(ExecWorkflow) as w2:
        w2.add(FunctionExec(TestMethods, "failing_static"))

    with plan.new_workflow(ExecWorkflow) as w3:
        w3.pre_exec.append(w2)
        w3.add(FunctionExec(TestMethods, "working_class_method"))
        w3.add(FunctionExec(TestMethods, "working_class_method"))
        w3.add(FunctionExec(TestMethods, "working_class_method"))

    with plan.new_workflow(ExecWorkflow) as w4:
        w4.pre_exec.append(w1)
        w4.add(FunctionExec(TestMethods, "working_class_method"))
        w4.add(FunctionExec(TestMethods, "working_static"))
        w4.post_exec.append(w1)

    with plan.new_workflow(ExecWorkflow) as w5:
        w5.add(FunctionExec(TestMethods, "working_static"))

    vars = Vars()

    with ProgressDisplay() as display:

        plan_w1 = w1.workflow_plan

        assert plan_w1.full_len == 1
        result, _ = SyncWorkflowRuntime(
            plan_w1, display.add(plan_w1.workflow.id, plan_w1.full_len), None, vars
        ).result

        _print(result.dump())
        assert result.num == 1
        assert result.success == 1
        assert result.status == Status.success

        plan_w2 = w2.workflow_plan

        result, _ = SyncWorkflowRuntime(
            plan_w2, display.add(plan_w2.workflow.id, plan_w2.full_len), None, vars
        ).result

        _print(result.dump())

        assert result.num == 1
        assert result.failed == 1
        assert result.status == Status.failed

        plan_w3= w3.workflow_plan

        result, _ = SyncWorkflowRuntime(
            plan_w3, display.add(plan_w3.workflow.id, plan_w3.full_len), None, vars
        ).result

        _print(result.dump())

        assert result.skipped == 3
        assert result.setup_results[0].failed == result.failed
        assert result.status == Status.failed

        plan_w4 = w4.workflow_plan

        result, _ = SyncWorkflowRuntime(
            plan_w4, display.add(plan_w4.workflow.id, plan_w4.full_len), None, vars
        ).result

        _print(result.dump())

        assert result.num == 4
        assert result.success == 4
        assert result.setup_results[0].success == 1
        assert result.teardown[0].success == 1
        assert result.status == Status.success

        result = WorkflowResult.mark_skipped(w5.workflow_plan)

        _print(result.dump())

        assert result.status == Status.skipped
        assert result.setup_results == ()
        assert result.exec_results == ()
        assert result.skipped == 0

def test_adding_a_non_exec_raises():
    with pytest.raises(TypeError, match="not an Exec"):
        ExecWorkflow().add(TestMethods, "working_static")

def test_sync_runtime():
    plan = Plan()

    with plan.new_workflow(ExecWorkflow) as w1:
        w1.add(FunctionExec(TestMethods, "working_static"))
    with plan.new_workflow(ExecWorkflow) as w2:
        w2.add(FunctionExec(TestMethods, "failing_static"))

    with plan.new_workflow(ExecWorkflow) as w3:
        w3.pre_exec.append(w2)
        w3.add(FunctionExec(TestMethods, "working_class_method"))
        w3.add(FunctionExec(TestMethods, "working_class_method"))
        w3.add(FunctionExec(TestMethods, "working_class_method"))
        w3.after(w2)

    with plan.new_workflow(ExecWorkflow) as w4:
        w4.pre_exec.append(w1)
        w4.add(FunctionExec(TestMethods, "working_class_method"))
        w4.add(FunctionExec(TestMethods, "working_static"))
        w4.post_exec.append(w1)
        w4.after(w3)

    with plan.new_workflow(ExecWorkflow) as w5:
        w5.after(w1)
        w5.add(FunctionExec(TestMethods, "failing_static"))

    graph = {_id: w.workflow_dependencies for _id, w in plan.workflows.items()}
    workflows = TopologicalSorter(graph)
    workflows.prepare()
    vars = Vars()
    workflow_plan = {_id: w.workflow_plan for _id, w in plan.workflows.items()}

    with SyncRuntime(workflows, workflow_plan, None, vars) as runtime:
        result = runtime.run()
    _print(result.dump())

    assert result.skipped == 2
    assert result.failed == 2
    assert result.success == 1

    assert len(result.workflow_results) == 5
