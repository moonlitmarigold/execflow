"""The engine that loads a plan's dependencies and hands its workflows to a runtime."""

import json
from graphlib import TopologicalSorter
from itertools import chain, product
from termlog import debug, LogClass

from ..core import DependencyScope
from ..plan import Plan
from ..runtime import SyncRuntime
from ..vars import Vars


class Engine(LogClass):
    """Runs a plan: loads its dependencies, then hands its workflows to a runtime in dependency order.

    The data and connection dependencies of all workflows go into the run scope first. The workflows are then
    sorted by their `Workflow.after()` ids and run by the runtime from `return_runtime()`.

    Attributes:
        plan: The plan to run.
        scope: The run scope the dependencies are loaded into.
        vars: The run's vars, handed to the runtime.
        workflows: The plan's workflows by id.
        dependency_types: The workflow attributes whose dependencies are loaded into the run scope.
        scope_dep: The dependencies of every workflow from `dependency_types`, in plan order.
    """

    dependency_types = [
        "data_dependencies",
        "connection_dependencies",
    ]

    def __init__(self, _plan:Plan, scope:DependencyScope, vars:Vars):
        self.plan, self.scope, self.vars = _plan, scope, vars
        self.workflows = self.plan.workflows
        self.scope_dep = self.return_scope_dep(self.dependency_types)

    def return_scope_dep(self, _types:list):
        """Returns the dependencies listed under the `_types` attributes of every workflow, in plan order."""
        return list(
            chain.from_iterable([getattr(workflow, _type)
             for workflow, _type in product(
                self.workflows.values(), _types
            )])
        )
    
    @staticmethod
    def return_runtime(*args):
        """Returns the runtime that runs the workflows, built from `args`: a `SyncRuntime` for now."""
        return SyncRuntime(*args)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass


    def run(self):
        """Loads the workflows' dependencies into the scope, sorts the workflows and runs them in the runtime."""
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
            result = runtime.run()

        # 5. Exit
        print(json.dumps(result.dump(), indent=4))
