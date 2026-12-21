"""The plan that collects workflows before anything runs."""

from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from .workflow import Workflow


@dataclass
class Plan:
    """The plan that CLI models add their work to, before anything is executed.

    Attributes:
        workflows: Every workflow in the plan by its id, in the order they were added.
    """

    workflows: dict[UUID, Workflow] = field(default_factory=dict)

    def new_workflow[W: Workflow](self, type_: type[W]) -> W:
        """Creates a `type_` workflow, adds it to the plan and returns it."""
        workflow = type_()
        self.workflows[workflow.id] = workflow
        return workflow

    def dump(self) -> list[dict[str, Any]]:
        """Returns the plan as JSON data, one `WorkflowPlan.dump()` per workflow."""
        return [workflow.workflow_plan.dump() for workflow in self.workflows.values()]
