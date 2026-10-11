from typing import ClassVar, Self

import structlog
from termlog import divider

from .dependency import Dependency, DependencyScope
from .plan import Plan
from .engine import Engine
from .vars import Vars

logger = structlog.get_logger(__name__)


class Pipeline:
    """Holds the plan and the run scope. The run dependencies are loaded on enter and exited on leave.

    RUN_DEPENDENCIES is the one place that decides what is loaded for the whole run, before the plan exists
    (e.g. a session that the CLI models read while they are parsed). Running the plan isn't built: it is being
    redesigned to run workflows concurrently in threads or processes.
    """

    RUN_DEPENDENCIES: ClassVar[tuple[type[Dependency], ...]] = ()

    def __init__(self):
        self.logger = logger.bind(pipeline=type(self).__name__)
        self.plan = Plan()
        self.scope = DependencyScope()
        self.vars = Vars()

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
        """Log the built plan, then run it with an Engine on the run scope and vars."""
        divider("Plan built")
        self.logger.info("plan_built", plan=self.plan.dump())

        divider("Engine")
        Engine(self.plan, self.scope, self.vars).run()



    def __exit__(self, exc_type, exc_val, exc_tb):
        divider("Exit")
        self.scope.close()
