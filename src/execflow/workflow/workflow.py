from dataclasses import dataclass, field
from typing import Any, Self
from uuid import UUID, uuid4
from itertools import chain

from pydantic import ImportString, TypeAdapter

from execflow.dependency import Dependency
from execflow.execs import IMPORT_PATH, Exec
from .dataclasses import WorkflowPlan
from ..execs import ExecCheck

DEPENDENCY_PATHS = TypeAdapter(list[ImportString[type]])


@dataclass
class Workflow:
    """A group of execs that run together, after their data, connection and workflow dependencies.

    It is used as a context manager while a command fills it.
    """

    id: UUID = field(default_factory=uuid4)
    execs: list[Exec] = field(default_factory=list)
    data_dependencies: list[type[Dependency]] = field(default_factory=list)
    connection_dependencies: list[type[Dependency]] = field(default_factory=list)
    workflow_dependencies: list[UUID] = field(default_factory=list)

    pre_exec:list["Workflow"] = field(default_factory=list)
    post_exec:list["Workflow"] = field(default_factory=list)
    checks:list[ExecCheck] = field(default_factory=list)

    @property
    def workflow_plan(self) -> WorkflowPlan:
        """A new plan of this workflow, with the plans of its pre and post workflows as setup and teardown."""
        return WorkflowPlan(
            self, self.id, self.data_dependencies, self.connection_dependencies, self.workflow_dependencies,
            tuple([w.workflow_plan for w in self.pre_exec]),
            tuple(self.execs),
            self.checks,
            tuple([w.workflow_plan for w in self.post_exec])
        )

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.add_sub_dependencies()

    def add_sub_dependencies(self):
        """Add the data and connection dependencies of the pre and post workflows, and of theirs, to this
        workflow's own, each once, so the engine loads them with this workflow."""
        for workflow in (*self.pre_exec, *self.post_exec):
            workflow.add_sub_dependencies()
            self.data_dependencies = list(dict.fromkeys([*self.data_dependencies, *workflow.data_dependencies]))
            self.connection_dependencies = list(
                dict.fromkeys([*self.connection_dependencies, *workflow.connection_dependencies])
            )

    def add(self, *execs: Exec) -> Self:
        """Append `execs` to run in order.

        Raises:
            TypeError: If one of them is not an Exec.
        """
        for exec_ in execs:
            if not isinstance(exec_, Exec):
                raise TypeError(f"{exec_!r} is not an Exec, e.g. wrap a method in FunctionExec(owner, method)")
        self.execs.extend(execs)
        return self

    def add_data(self, *deps: type[Dependency]) -> Self:
        """Append data dependencies the engine loads before this workflow runs."""
        self.data_dependencies.extend(deps)
        return self

    def add_connection(self, *deps: type[Dependency]) -> Self:
        """Append connection dependencies the engine loads before this workflow runs."""
        self.connection_dependencies.extend(deps)
        return self

    def after(self, *workflows: "Workflow") -> Self:
        """Run this workflow only after `workflows` are done, so it sees the vars they wrote."""
        self.workflow_dependencies.extend(workflow.id for workflow in workflows)
        return self

    def dependencies(self) -> list[type[Dependency]]:
        """The data and connection dependencies, then what the execs need, each once."""
        needs = [dep for exec_ in self.execs for dep in exec_.NEEDS]
        return list(dict.fromkeys([*self.data_dependencies, *self.connection_dependencies, *needs]))

    def dump(self) -> dict[str, Any]:
        """The workflow as JSON data, with classes as import paths."""
        return {
            "workflow": IMPORT_PATH.dump_python(type(self), mode="json"),
            "id": str(self.id),
            "data_dependencies": DEPENDENCY_PATHS.dump_python(self.data_dependencies, mode="json"),
            "connection_dependencies": DEPENDENCY_PATHS.dump_python(self.connection_dependencies, mode="json"),
            "workflow_dependencies": [str(uuid) for uuid in self.workflow_dependencies],
            "execs": [exec_.dump() for exec_ in self.execs],
        }
    
    def __iter__(self):
        return chain.from_iterable([self.execs])
        


class ExecWorkflow(Workflow):
    """Workflow for commands without lasting effects, e.g. listing servers."""


class FileWorkflow(Workflow):
    """Workflow whose execs write files. The temp copy, commit and cache from the design notes aren't built yet."""
