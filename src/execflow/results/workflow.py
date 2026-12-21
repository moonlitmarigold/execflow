"""Results of workflows and of whole runtime runs."""

from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING
from functools import cached_property

from .base import StatusCount, SingleStatus, Status
from .exec import ExecResult
from .checks import MultiCheckResult
from ..execs.base import IMPORT_PATH

# only for the annotations: execflow.workflow imports execs, which import the results
if TYPE_CHECKING:
    from ..workflow import WorkflowPlan

@dataclass(frozen=True)
class WorkflowResult(StatusCount):
    """The outcome of one workflow plan, with the results of its setup, execs, verify checks and teardown.

    Attributes:
        workflow_plan: The plan that ran.
        started_at: When it started, or None if it was skipped.
        duration_ms: How long it ran, or None if it was skipped.
        setup_results: The result of each setup workflow.
        exec_results: The result of each exec.
        verify_results: The results of the verify checks.
        teardown: The result of each teardown workflow.
        is_skipped: True if the workflow never ran.
    """

    result_name = "WorkflowResult"

    workflow_plan:"WorkflowPlan"
    started_at:datetime
    duration_ms:float

    setup_results:tuple["WorkflowResult", ...]
    exec_results:tuple[ExecResult, ...]
    verify_results:MultiCheckResult
    teardown:tuple["WorkflowResult", ...]
    is_skipped:bool

    @classmethod
    def count(
        cls, _execs:list|tuple, setup_results:tuple["WorkflowResult"], exec_results:tuple[SingleStatus],
        verify_results:MultiCheckResult, teardown:tuple["WorkflowResult"], workflow_plan:"WorkflowPlan",
        started_at:datetime, duration_ms:float
    ):
        """Returns the result with the exec, setup, verify and teardown results counted together by status.

        `num` is the plan's `full_len`, so it counts the steps of the setup and teardown workflows too.
        """
        _cls = StatusCount.count(_execs, exec_results)

        status_count = {
            str(s): getattr(_cls, str(s)) +
                    sum([getattr(setup, str(s)) for setup in setup_results]) +
                    getattr(verify_results, str(s)) +
                    sum([getattr(tear, str(s)) for tear in teardown])

            for s in Status
        }

        return cls(**{
            **status_count,
            "num": workflow_plan.full_len,
            "setup_results":setup_results, "exec_results":exec_results,
            "verify_results":verify_results, "teardown":teardown,
            "workflow_plan":workflow_plan, "started_at":started_at, "duration_ms":duration_ms,
            "is_skipped":False
        })

    @classmethod
    def mark_skipped(cls, workflow_plan:"WorkflowPlan"):
        """Returns the result of a workflow that never ran: all `full_len` of its steps count as skipped."""
        return cls(
            0, 0, 0, workflow_plan.full_len, 0, workflow_plan.full_len,
            workflow_plan,
            None, None,
            (), (), MultiCheckResult(0, 0, 0, 0, 0, 0, ()), (),
            True
        )

    def dump(self, _super:bool=True):
        """Returns the result as JSON data, with the nested results dumped too."""
        return {
            **super().dump(),
            "workflow_id": str(self.workflow_plan.id),
            "workflow": IMPORT_PATH.dump_python(type(self.workflow_plan.workflow), mode="json"),
            "ok": self.ok,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "duration_ms": self.duration_ms,
            "setup_results": [x.dump() for x in self.setup_results],
            "exec_results": [x.dump() for x in self.exec_results],
            "verify_results": self.verify_results.dump(),
            "teardown": [x.dump() for x in self.teardown],
            "status":self.status,
        }

    @property
    def ok(self):
        """False for a skipped workflow, otherwise as counted."""
        if self.is_skipped:
            return False
        return super().ok

    @property
    def status(self):
        """`skipped` if the workflow never ran, `failed` if anything in it failed, else `success`."""
        if self.is_skipped:
            return Status.skipped
        if self.failed != 0:
            return Status.failed
        return Status.success

@dataclass(frozen=True)
class RuntimeResult(StatusCount):
    """The outcome of one runtime run: workflow status counts and each workflow's result.

    Attributes:
        workflow_results: Each workflow's result, in run order.
    """

    result_name = "RuntimeResult"

    workflow_results:list[WorkflowResult]

    @classmethod
    def count(cls, _execs:list|tuple, results:list[WorkflowResult]):
        """Returns the workflow `results` counted by status, with `num` set to the number of planned workflows."""
        _cls = StatusCount.count(_execs, results)

        return cls(
            **{
                **_cls.dump(False)
            },
            workflow_results=results
        )

    def dump(self, _super:bool=True):
        """Returns the result as JSON data, with each workflow result dumped too."""
        return {
            **super().dump(),
            "workflow_results":[w.dump() for w in self.workflow_results]
        }