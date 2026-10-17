from graphlib import TopologicalSorter

from termlog import LogClass, debug, log_event, ContextEvent
from uuid import UUID
from functools import wraps, partial
from collections import Counter
from typing import Optional

from ..workflow import Workflow, WorkflowPlan
from ..dependency import DependencyScope
from ..vars import Vars
from ..execs import Exec, Checks
from ..results import Status, ExecResult, WorkflowResult
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class RuntimeResult:

    num_workflows:int
    workflow_results:list[WorkflowResult]

    failed:int
    success:int
    warning:int

@dataclass
class SyncRuntime(LogClass):
    """Runs the ready workflows one after another in this thread and publishes the vars each one wrote to the run.
    A workflow is marked done when its result counts as a success."""

    workflow_ids:TopologicalSorter[UUID]
    workflows:dict[UUID, Workflow]
    scope:DependencyScope
    vars:Vars

    def __post_init__(self):
        self.console_logger.info("Starting Runtime")

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.console_logger.info("Stopping Runtime")
        pass

    def run(self):
        """Run workflows as the sorter releases them, until none are left or there were more rounds than workflows."""

        # 1. Run the workflows in their respective order
        # 2. all execs (workflows for creating tmp dirs, etc. are in pre/post Exec)
        # 3. Run checks to confirm all working
        # 4. Save results
        results = list()
        _iter = 0
        while self.workflow_ids.is_active():
            _iter +=1

            ready = self.workflow_ids.get_ready()
            debug(f"Iteration: {_iter}")
            debug(f"Remaining Runs: {ready}")
            for _id in ready:
                workflow, plan = self.workflows[_id], self.workflows[_id].workflow_plan
                
                res, local = SyncWorkflowRuntime(
                    workflow, plan, self.scope, self.vars.child()
                ).result

                self.vars.publish(local)
                if res.ok:
                    self.workflow_ids.done(_id)
                else:
                    #self.console_logger.error(f"Workflow {res.id} has had an error")
                    # Logic for dependent Workflows
                    pass

                results.append(res)
            if not ready:
                break
                

            if _iter > len(self.workflows):
                debug("Broke due to long iter")
                break
        return results


@dataclass
class SyncWorkflowRuntime(LogClass):
    """Runs one workflow's execs in order when it is created, up to the first failed exec. `result` holds the
    WorkflowResult and the vars layer the execs wrote to."""

    workflow:Workflow
    workflow_plan:WorkflowPlan
    scope:DependencyScope
    vars:Vars

    result:tuple[WorkflowResult, Vars] = None

    def __post_init__(self):
        self.run = self.log_context_to_file_wrapper(self.wrap_run(self.run))
        self.result =  self.run()

    def wrap_run(self, func):
        """Wrap `func` so it runs on a new child layer of `vars` and returns a WorkflowResult with that layer."""
        @wraps(func)
        def wrapper():
            local = self.vars.child()

            result = func(self.workflow_plan, local)

            ContextEvent.update(result.dump())

            return result, local

        return wrapper

    def run(self, workflow:WorkflowPlan, local:Vars) -> WorkflowResult:
        """Run the workflow's execs with `local` until one fails; return the exec results and the number of execs."""
        return self.run_workflow(workflow, local)


    def run_workflow(self, workflow:WorkflowPlan, local:Vars) -> WorkflowResult:
        """Run the setup plans, every exec, the verify checks and the teardown plans with `local`, and count
        the result."""
        debug(f"Executing Workflow Plan {workflow.id}")
        setup = tuple([self.run_workflow(w, local) for w in workflow.setup])

        _execs = tuple([
            self.run_single_exec(_exec, local)
            for _exec in workflow.exec
        ])

        verify = Checks(workflow.verify)(local=local)
        teardown = tuple([self.run_workflow(w, local) for w in workflow.teardown])
        debug("Finished with Workflow Plan {workflow.id}")
        return WorkflowResult.count(
            workflow.exec,
            setup, _execs, verify, teardown
        )

    def run_single_exec(self, _exec:Exec, local:Vars) -> ExecResult:
        """Run `_exec` and return its result; an exception becomes a failed result instead of propagating."""
        try:
            _exec.run(self.scope, local)
            return ExecResult.success(_exec.name)
        except Exception as exe:
            return ExecResult.from_exception(_exec.name, exe)
            


