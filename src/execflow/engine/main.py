from graphlib import TopologicalSorter
from itertools import chain, product
from termlog import debug, LogClass

from ..dependency import DependencyScope
from ..plan import Plan
from ..runtime import SyncRuntime
from ..vars import Vars


class Engine(LogClass):
    """Runs a plan: loads the data and connection dependencies of all its workflows into the run scope, then hands
    the workflows, ordered by their workflow dependencies, to a runtime."""

    dependency_types = [
        "data_dependencies",
        "connection_dependencies",
    ]

    def __init__(self, _plan:Plan, scope:DependencyScope, vars:Vars):
        self.plan, self.scope, self.vars = _plan, scope, vars
        self.workflows = self.plan.workflows
        self.scope_dep = self.return_scope_dep(self.dependency_types)

    def return_scope_dep(self, _types:list):
        """The dependencies listed under the `_types` attributes of every workflow, in plan order."""
        return list(
            chain.from_iterable([getattr(workflow, _type)
             for workflow, _type in product(
                self.workflows.values(), _types
            )])
        )
    
    @staticmethod
    def return_runtime(*args):
        """The runtime that runs the workflows, built from `args`: a SyncRuntime for now."""
        return SyncRuntime(*args)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


    def run(self):
        """Load the workflows' dependencies into the scope, sort the workflows and run them in the runtime."""
        # 1. Get all deps from the workflows // load in the scope
        # 2. Resolve order (handeld by the deps)
        self.scope.load_all(self.scope_dep)
        # Log: Loaded dependencies
        
        # 3. Resolve workflow order (depending on the uuids)
        graph = {_id: w.workflow_dependencies for _id, w in self.workflows.items()}
        workflows = TopologicalSorter(graph)
        workflows.prepare()
        # Log: Resolved Workflow order
        debug(workflows)

        # 4. Run (a)sync all the workflows (threads and mp later) -> Config
        workflow_plan = {_id:w.workflow_plan for _id, w in self.workflows.items()}
        with self.return_runtime(workflows, workflow_plan, self.scope, self.vars) as runtime:
            runtime.run()

        # 5. Exit

