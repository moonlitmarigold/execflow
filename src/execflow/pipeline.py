from collections.abc import Callable, Iterable
from functools import partial
from typing import ClassVar, Self

import structlog
from termlog import divider

from .dependency import Dependency, DependencyScope
from .plan import Plan
from .progress import ProgressDisplay
from .workflow import Workflow

logger = structlog.get_logger(__name__)


class Pipeline:
    """Runs a plan. The run dependencies are loaded on enter and exited on leave; each workflow runs its execs in a
    child scope that also holds the workflow's own dependencies. Every step is logged and shown in the terminal.

    RUN_DEPENDENCIES is the one place that decides what is loaded for the whole run, before the plan exists
    (e.g. a session that the CLI models read while they are parsed).
    """

    RUN_DEPENDENCIES: ClassVar[tuple[type[Dependency], ...]] = ()

    def __init__(self):
        self.logger = logger.bind(pipeline=type(self).__name__)
        self.plan = Plan()
        self.scope = DependencyScope()

    def __enter__(self) -> Self:
        divider("Init")
        try:
            self.load(self.scope, self.RUN_DEPENDENCIES, phase="init")
        except BaseException:
            # __exit__ doesn't run when __enter__ raises, so exit what was loaded so far here
            self.scope.close()
            raise
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        divider("Exit")
        self.scope.close()

    def run(self):
        """Run every workflow of the plan, in the order they were added."""
        divider("Run")
        self.logger.info("plan_built", plan=self.plan.dump())
        for workflow in self.plan.workflows.values():
            self.run_workflow(workflow)

    def run_workflow(self, workflow: Workflow):
        """Load the workflow's dependencies into a child scope, run its execs, then exit that scope.

        Raises:
            NotImplementedError: The workflow waits for other workflows; that ordering isn't built yet.
        """
        if workflow.workflow_dependencies:
            raise NotImplementedError(
                f"workflow {workflow.id} waits for {[str(uuid) for uuid in workflow.workflow_dependencies]}, "
                f"but ordering workflows by their dependencies isn't built yet"
            )
        kind = type(workflow).__name__
        with DependencyScope(parent=self.scope) as scope:
            self.load(scope, workflow.dependencies(), phase=f"{kind} dependencies")
            self.run_steps(kind, [(exec_.name, partial(exec_.run, scope)) for exec_ in workflow.execs])

    def load(self, scope: DependencyScope, deps: Iterable[type[Dependency]], phase: str):
        """Load `deps` into `scope` in dependency order, one progress step each."""
        self.run_steps(phase, [(cls.__name__, partial(scope.load, cls)) for cls in scope.resolve(deps)])

    def run_steps(self, phase: str, steps: list[tuple[str, Callable[[], object]]]):
        """Run each (name, step) in order. The first failure is logged with its traceback and re-raised."""
        total = len(steps)
        self.logger.info("phase_started", phase=phase, total=total)
        with ProgressDisplay(phase, total) as display:
            for done, (name, step) in enumerate(steps, start=1):
                log = self.logger.bind(phase=phase, step=name, done=done, total=total)
                display.started(name)
                try:
                    step()
                except Exception:
                    display.failed(name)
                    log.exception("step_failed")  # ERROR, so the traceback also lands on the console
                    raise
                log.info("step_finished")
                display.finished(name)
