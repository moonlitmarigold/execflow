from dataclasses import dataclass, field
from typing import Any
from uuid import UUID, uuid4
from itertools import chain
from pydantic import ImportString, TypeAdapter

from execflow.dependency import Dependency
from execflow.execs import IMPORT_PATH, Exec, ExecCheck, Checks

DEPENDENCY_PATHS = TypeAdapter(list[ImportString[type]])

@dataclass(frozen=True)
class WorkflowPlan:
    """A workflow resolved into what the runtime runs: setup workflows, execs, verify checks and teardown
    workflows, with the workflow's dependencies."""

    workflow:Any
    id: UUID
    data_dependencies: list[type[Dependency]] 
    connection_dependencies: list[type[Dependency]] 
    workflow_dependencies: list[UUID]

    setup: tuple["WorkflowPlan", ...]
    exec: tuple[Exec, ...]
    verify: tuple[ExecCheck]
    teardown: tuple["WorkflowPlan", ...]
    
    def dump(self):
        """The plan as JSON data with setup and teardown plans nested; execs and checks are placeholders."""
        return {
            "workflow": IMPORT_PATH.dump_python(type(self), mode="json"),
            "id": str(self.id),
            "data_dependencies": DEPENDENCY_PATHS.dump_python(self.data_dependencies, mode="json"),
            "connection_dependencies": DEPENDENCY_PATHS.dump_python(self.connection_dependencies, mode="json"),
            "workflow_dependencies": [str(uuid) for uuid in self.workflow_dependencies],
            "setup":[w.dump() for w in self.setup],
            "exec":['1' for x in self.exec],
            "verify":['2' for x in self.verify],
            "teardown":[w.dump() for w in self.teardown]
        }