from dataclasses import dataclass

from .base import StatusCount, SingleStatus
from .exec import ExecResult
from .checks import MultiCheckResult

@dataclass(frozen=True)
class WorkflowResult(StatusCount):
    """The outcome of one workflow plan: exec status counts, each exec's result, the verify checks and the
    results of its setup and teardown workflows."""

    result_name = "WorkflowResult"

    setup_results:tuple["WorkflowResult", ...]
    exec_results:tuple[ExecResult, ...]
    verify_results:MultiCheckResult
    teardown:tuple["WorkflowResult", ...]

    @classmethod
    def count(cls, _execs:list|tuple, setup_results:tuple["WorkflowResult"], exec_results:tuple[SingleStatus], verify_results:MultiCheckResult, teardown:tuple["WorkflowResult"]):
        """Count `exec_results` by status, with `num` set to the number of `_execs`. Setup, verify and teardown
        results are kept but not counted."""
        _cls = StatusCount.count(_execs, exec_results)

        return cls(**{
            **_cls.dump(False),
            "setup_results":setup_results, "exec_results":exec_results,
            "verify_results":verify_results, "teardown":teardown
        })

    def dump(self, _super:bool=True):
        """The result as JSON data, with the nested results dumped too."""
        return {
            **super().dump(),
            "setup_results": [x.dump() for x in self.setup_results],
            "exec_results": [x.dump() for x in self.exec_results],
            "verify_results": self.verify_results.dump(),
            "teardown": [x.dump() for x in self.teardown],
        }
