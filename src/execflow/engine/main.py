from graphlib import TopologicalSorter
from itertools import chain, product
from termlog import debug, LogClass

from ..dependency import DependencyScope
from ..plan import Plan
from ..runtime import SyncRuntime
from ..vars import Vars


class Engine(LogClass):

    dependency_types = [
        "data_dependencies",
        "connection_dependencies",
    ]

    def __init__(self, _plan:Plan, scope:DependencyScope, vars:Vars):
        self.plan, self.scope, self.vars = _plan, scope, vars
        self.workflows = self.plan.workflows
        self.scope_dep = self.return_scope_dep(self.dependency_types)

    def return_scope_dep(self, _types:list):
        return list(
            chain.from_iterable([getattr(workflow, _type)
             for workflow, _type in product(
                self.workflows.values(), _types
            )])
        )
    
    @staticmethod
    def return_runtime(*args):
        return SyncRuntime(*args)

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        pass

    def run(self):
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
        with self.return_runtime(workflows, self.workflows, self.scope, self.vars) as runtime:
            runtime.run()

        # 5. Exit

