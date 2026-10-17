from dataclasses import dataclass

from .base import StatusCount, SingleStatus
from .exec import ExecResult
from .checks import MultiCheckResult

@dataclass(frozen=True)
class WorkflowResult(StatusCount):

    result_name = "WorkflowResult"

    setup_results:tuple["WorkflowResult", ...]
    exec_results:tuple[ExecResult, ...]
    verify_results:MultiCheckResult
    teardown:tuple["WorkflowResult", ...]

    @classmethod
    def count(cls, _execs:list|tuple, setup_results:tuple["WorkflowResult"], exec_results:tuple[SingleStatus], verify_results:MultiCheckResult, teardown:tuple["WorkflowResult"]):
        _cls = StatusCount.count(_execs, exec_results)

        return cls(**{
            **_cls.dump(False),
            "setup_results":setup_results, "exec_results":exec_results,
            "verify_results":verify_results, "teardown":teardown
        })

    def dump(self, _super:bool=True):
        return {
            **super().dump(),
            "setup_results": [x.dump() for x in self.setup_results],
            "exec_results": [x.dump() for x in self.exec_results],
            "verify_results": self.verify_results.dump(),
            "teardown": [x.dump() for x in self.teardown],
        }
