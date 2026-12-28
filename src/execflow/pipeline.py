"""The pipeline that owns the plan, the run scope and the vars of one run."""

from typing import ClassVar, Self

import structlog
from termlog import divider

from .core import Dependency, DependencyScope
from .plan import Plan
from .engine import Engine
from .vars import Vars
#from .conf import Config

logger = structlog.get_logger(__name__)


class Pipeline:
    """Holds the plan, the run scope and the vars of one run.

    The run dependencies are loaded on enter and exited on leave. `RUN_DEPENDENCIES` is the one place that
    decides what is loaded for the whole run, before the plan exists (e.g. a session that the CLI models read
    while they are parsed). `run()` hands the plan to an `Engine`, which runs the workflows one after another
    for now; running them in threads or processes comes later.

    Attributes:
        plan: The plan the CLI models add their workflows to.
        scope: The run scope, the parent of every workflow's dependencies.
        vars: The run's vars, which every workflow reads through to.
    """

    def __init__(self, config:Config):
        self.plan = Plan()
        self.scope = DependencyScope()
        self.vars = Vars()
        self.config = config

    def __enter__(self) -> Self:
        divider("Init")
        try:
            self.scope.load_all(self.RUN_DEPENDENCIES)
        except BaseException:
            # __exit__ doesn't run when __enter__ raises, so exit what was loaded so far here
            self.scope.close()
            raise
        return self

    def run(self):
        """Logs the built plan, then runs it with an `Engine` on the run scope and vars."""
        divider("Plan built")
        self.logger.info("plan_built", plan=self.plan.dump())

        divider("Engine")
        Engine(self.plan, self.scope, self.vars).run()



    def __exit__(self, exc_type, exc_val, exc_tb):
        divider("Exit")
        self.scope.close()
