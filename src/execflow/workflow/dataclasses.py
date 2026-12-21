"""The workflow plan, a workflow resolved into what the runtime runs."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4
from itertools import chain
from pydantic import ImportString, TypeAdapter
from functools import cached_property

from execflow.dependency import Dependency
from execflow.execs import IMPORT_PATH, Exec, ExecCheck, Checks

DEPENDENCY_PATHS = TypeAdapter(list[ImportString[type]])

@dataclass(frozen=True)
class WorkflowPlan:
    """A workflow resolved into what the runtime runs, with the workflow's dependencies.

    Attributes:
        workflow: The workflow the plan was made from.
        id: The workflow's id.
        data_dependencies: The data dependencies the engine loads before the run.
        connection_dependencies: The connection dependencies the engine loads before the run.
        workflow_dependencies: The ids of the workflows this one runs after.
        setup: The plans of the workflows that run before the execs.
        exec: The execs, in order.
        verify: The checks that run after the execs.
        teardown: The plans of the workflows that run last.
    """

    workflow:Any
    id: UUID
    data_dependencies: list[type[Dependency]] 
    connection_dependencies: list[type[Dependency]] 
    workflow_dependencies: list[UUID]

    setup: tuple["WorkflowPlan", ...]
    exec: tuple[Exec, ...]
    verify: tuple[ExecCheck]
    teardown: tuple["WorkflowPlan", ...]

    # needs cache -> hash key for the workflow
    def dump(self):
        """Returns the plan as JSON data with setup and teardown plans nested and each exec and check dumped."""
        return {
            "workflow": IMPORT_PATH.dump_python(type(self.workflow), mode="json"),
            "id": str(self.id),
            "data_dependencies": DEPENDENCY_PATHS.dump_python(self.data_dependencies, mode="json"),
            "connection_dependencies": DEPENDENCY_PATHS.dump_python(self.connection_dependencies, mode="json"),
            "workflow_dependencies": [str(uuid) for uuid in self.workflow_dependencies],
            "full_len":self.full_len,
            "setup":[w.dump() for w in self.setup],
            "exec":[_exec.dump() for _exec in self.exec],
            "verify":[check.dump() for check in self.verify],
            "teardown":[w.dump() for w in self.teardown],
        }

    @cached_property
    def full_len(self):
        """The number of steps: execs and verify checks, plus those of the setup and teardown plans."""
        setup = [s.full_len for s in self.setup]
        teardown = [t.full_len for t in self.teardown]

        return sum(setup) + len(self.verify) + sum(teardown) + len(self.exec)