from graphlib import TopologicalSorter

from termlog import LogClass, debug, log_event, ContextEvent
from uuid import UUID
from functools import wraps, partial
from collections import Counter
from typing import Optional

from ..workflow import Workflow
from ..dependency import DependencyScope
from ..vars import Vars
from ..execs import Exec, ExecResult, Status
from dataclasses import dataclass, asdict

@dataclass()
class WorkflowResult:
    """The outcome of one workflow run: the result of each exec that ran, counted by status."""

    num_exec:int
    run_exec:int
    exec_results:list[ExecResult]

    failed:int
    success:int
    warning:int

    workflow:Workflow
    pre_workflows:Optional[list["WorkflowResult"]] = None
    post_workflows:Optional[list["WorkflowResult"]] = None

    @property
    def is_success(self):
        if self.pre_workflows and self.pre_workflows.failed != 0:
            return False
        if self.post_workflows and self.post_workflows != 0:
            return False
        return self.failed == 0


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
                workflow = self.workflows[_id]
                self.logger.info('One run')
                
                res, local = SyncWorkflowRuntime(
                    workflow, self.scope, self.vars.child()
                ).result

                self.vars.publish(local)
                if res.is_success:
                    self.workflow_ids.done(_id)
                else:
                    self.console_logger.error(f"Workflow {res.workflow.id} has had an error")
                    # Logic for dependent Workflows
                    pass

                results.append(res)
            if not ready:
                break
                

            if _iter > len(self.workflows):
                debug("Broke due to long iter")
                break
        return results


# IDEA: Hooks inside a wrapped function to collect results automatically
@dataclass
class SyncWorkflowRuntime(LogClass):
    """Runs one workflow's execs in order when it is created, up to the first failed exec. `result` holds the
    WorkflowResult and the vars layer the execs wrote to."""

    workflow:Workflow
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

            result = func(self.workflow, local)

            ContextEvent.update({
                **asdict(self.workflow), "result":asdict(result)
            })

            return result, local

        return wrapper

    def run(self, workflow:Workflow, local:Vars) -> WorkflowResult:
        """Run the workflow's execs with `local` until one fails; return the exec results and the number of execs."""
        pre, post = workflow.pre_exec, workflow.post_exec
        pre_results = [self.run(_pre, local) if _pre else None for _pre in pre]
            
        
        execs = list(workflow)
        results = []
        for _exec in execs:
            results.append(result := self.run_single_exec(_exec, local))
            if result.status == Status.failed:
                break

        post_results =  [self.run(_post, local) if _post else None for _post in post]

        counter = Counter(r.status for r in results)

        return WorkflowResult(
            len(results), len(execs), results,
            counter[Status.failed], counter[Status.success], counter[Status.warning],
            workflow, pre_results, post_results
        )

    def run_single_exec(self, _exec:Exec, local:Vars) -> ExecResult:
        """Run `_exec` and return its result; an exception becomes a failed result instead of propagating."""
        res = ExecResult.success()
        try:
            _exec.run(self.scope, local)
        except Exception as e:
            res = ExecResult.from_exception(e)
        return res
            


