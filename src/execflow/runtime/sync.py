"""The runtime that runs workflows one after another in the current thread."""

import time
from datetime import UTC, datetime
from graphlib import TopologicalSorter

from termlog import LogClass, debug, ContextEvent, ProgressDisplay, ProgressBar
from uuid import UUID
from functools import wraps

from ..workflow import WorkflowPlan
from ..dependency import DependencyScope
from ..vars import Vars
from ..execs import Exec, ExecCheck
from ..results import Status, ExecResult, WorkflowResult, SingleCheckResult, MultiCheckResult, RuntimeResult
from dataclasses import dataclass


@dataclass
class SyncRuntime(LogClass):
    """Runs the ready workflows one after another in this thread.

    The vars a workflow wrote are published to the run only when its result is ok. A workflow that runs after a
    failed or skipped one is skipped.

    Attributes:
        workflow_ids: The prepared sorter that releases workflow ids once their workflow dependencies are done.
        workflows: The plan of each workflow by its id.
        scope: The run scope the execs read their dependencies from.
        vars: The run's vars, which each workflow gets a child layer of.
    """

    workflow_ids:TopologicalSorter[UUID]
    workflows:dict[UUID, WorkflowPlan]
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
        """Runs the workflows as the sorter releases them and returns the `RuntimeResult`."""
        # 1. Run the workflows in their respective order
        # 2. all execs (workflows for creating tmp dirs, etc. are in pre/post Exec)
        # 3. Run checks to confirm all working
        # 4. Save results
        results = list()
        workflow_states = {_id: Status.queued for _id, w in self.workflows.items()}

        _iter = 0
        with ProgressDisplay() as display:
            self.console_logger.info(f"Starting with {len(self.workflows)} Workflows")

            # Add all the bars
            bars = {_id: display.add(str(w.id), w.full_len) for _id, w in self.workflows.items()}
            while self.workflow_ids.is_active():
                _iter +=1

                ready = self.workflow_ids.get_ready()
                debug(f"Iteration: {_iter}")
                debug(f"Current Runs: {ready}")
                for _id in ready:
                    workflow_plan = self.workflows[_id]
                    if self.is_dependency_failed(workflow_states, workflow_plan):
                        res = WorkflowResult.mark_skipped(workflow_plan)
                        self.console_logger.error(f"Workflow {_id} has been skipped due to error in workflow-dependencies")
                        bars[_id].status(Status.skipped)
                    else:
                        res, local = SyncWorkflowRuntime(
                            workflow_plan, bars[_id], self.scope, self.vars
                        ).result


                        if not res.ok:
                            self.console_logger.error(f"Workflow {_id} has had an error")
                        else:
                            self.vars.publish(local)

                    self.workflow_ids.done(_id)
                    workflow_states[workflow_plan.id] = res.status
                    results.append(res)
        return RuntimeResult.count(self.workflows.values(), results)

    @staticmethod
    def is_dependency_failed(workflow_states:dict[UUID, Status], workflow_plan:WorkflowPlan):
        """Returns whether a workflow this one runs after failed or was skipped."""
        for dep_workflow in workflow_plan.workflow_dependencies:
            if workflow_states[dep_workflow] in (Status.failed, Status.skipped):
                return True
        return False


@dataclass
class SyncWorkflowRuntime(LogClass):
    """Runs one workflow plan as soon as it is created.

    The execs run in order; after the first failed exec the rest are skipped. The verify checks and the
    teardown run either way.

    Attributes:
        workflow_plan: The plan to run.
        bar: The progress bar the execs and checks advance.
        scope: The run scope the execs read their dependencies from.
        vars: The run's vars; the execs write into a child layer of them.
        result: The `WorkflowResult` and the vars layer the execs wrote to, set by `__post_init__`.
    """

    workflow_plan:WorkflowPlan
    bar:ProgressBar
    scope:DependencyScope
    vars:Vars

    result:tuple[WorkflowResult, Vars] = None

    def __post_init__(self):
        self.run = self.log_context_to_file_wrapper(self.wrap_run(self.run))
        self.result =  self.run()

    def wrap_run(self, func):
        """Wraps `func` so it runs on a new child layer of `vars` and returns its `WorkflowResult` with that layer."""
        @wraps(func)
        def wrapper():
            self.bar.start()
            local = self.vars.child()

            result = func(self.workflow_plan, local)

            ContextEvent.update(result.dump())

            return result, local

        return wrapper

    def run(self, workflow:WorkflowPlan, local:Vars) -> WorkflowResult:
        """Returns the `WorkflowResult` of running `workflow` with `local`; `run_workflow()` does the work."""
        return self.run_workflow(workflow, local)

    def run_workflow(self, workflow:WorkflowPlan, local:Vars) -> WorkflowResult:
        """Runs the setup plans, the execs, the verify checks and the teardown plans with `local`.

        The execs are skipped if a setup plan wasn't ok, and the execs after a failed one are skipped too.

        Returns:
            The `WorkflowResult`, counted over the setup, exec, verify and teardown results.
        """
        debug(f"Executing Workflow Plan {workflow.id}")
        started_at, start = datetime.now(UTC), time.perf_counter()

        # Run setup
        setup = tuple([self.run_workflow(w, local) for w in workflow.setup])

        # Run only if setup was ok
        if False in [w.ok for w in setup]:
            debug(f"Workflow {workflow.id} had an error during setup step")
            _execs = tuple([
                self.return_skipped(_exec)
                for _exec in workflow.exec
            ])
        else:
            _execs = []
            for i, _exec in enumerate(workflow.exec):
                single_result = self.run_single_exec(_exec, local)

                _execs.append(single_result)
                if single_result.status == Status.failed and i != len(workflow.exec) - 1:
                    _execs.extend([
                        self.return_skipped(_exec)
                        for _exec in workflow.exec[i+1:]
                    ])

        #Verify and teardown
        verify = MultiCheckResult.count(
            workflow.verify,
            [self.run_single_check(check, local) for check in workflow.verify]
        )
        teardown = tuple([self.run_workflow(w, local) for w in workflow.teardown])
        debug(f"Finished with Workflow Plan {workflow.id}")
        return WorkflowResult.count(
            workflow.exec,
            setup, _execs, verify, teardown,
            workflow, started_at, (time.perf_counter() - start) * 1000
        )

    def run_single_exec(self, _exec:Exec, local:Vars) -> ExecResult:
        """Runs `_exec` and returns its result; an exception becomes a failed result instead of propagating."""
        try:
            self.bar.started(_exec.exec_name)
            _exec.run(self.scope, local)
            self.bar.finished(_exec.exec_name)
            return ExecResult.success(_exec.exec_name)
        except Exception as exe:
            self.bar.failed(_exec.exec_name)
            return ExecResult.from_exception(_exec.exec_name, exe)

    def run_single_check(self, check:ExecCheck, local:Vars) -> SingleCheckResult:
        """Runs `check`, advances the bar by its result and returns it."""
        self.bar.started(check.exec_name)
        result = check.run(self.scope, local)
        if result.status is Status.failed:
            self.bar.failed(check.exec_name)
        else:
            self.bar.finished(check.exec_name)
        return result

    def return_skipped(self, _exec:Exec):
        """Marks `_exec` skipped on the progress bar and returns its skipped result."""
        self.bar.skipped(_exec.exec_name)
        return ExecResult.skipped(_exec.exec_name)

