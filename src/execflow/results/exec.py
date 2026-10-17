from .checks import SingleCheckResult, MultiCheckResult
from dataclasses import dataclass

@dataclass(frozen=True)
class ExecResult(SingleCheckResult):

    result_name = "ExecResult"

@dataclass(frozen=True)
class MultiExecResult(MultiCheckResult):

    result_name = "MultiExecResult"