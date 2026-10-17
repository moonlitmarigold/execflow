from dataclasses import dataclass, field
from typing import Any
from uuid import UUID

from .workflow import Workflow


@dataclass
class Plan:
    """The plan that CLI models add their work to, before anything is executed."""

    workflows: dict[UUID, Workflow] = field(default_factory=dict)

    def new_workflow[W: Workflow](self, type_: type[W]) -> W:
        """Create a `type_` workflow, add it to the plan and return it."""
        workflow = type_()
        self.workflows[workflow.id] = workflow
        return workflow

    def dump(self) -> list[dict[str, Any]]:
        """The plan as JSON data, one entry per workflow."""
        return [workflow.workflow_plan.dump() for workflow in self.workflows.values()]
