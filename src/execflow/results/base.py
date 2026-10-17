from enum import StrEnum, auto
from dataclasses import dataclass
from collections import Counter
import traceback
from symtable import Class
from typing import ClassVar


class Status(StrEnum):
    """How a check ended; a failed check marked `warning` ends as warning."""

    success = auto()
    failed = auto()
    warning = auto()
    skipped = auto()

@dataclass(frozen=True)
class BaseResult:

    result_name:ClassVar[str]

    def dump(self, _super:bool=True):
        if not _super:
            return {}
        return {"result_name":self.result_name}

@dataclass(frozen=True)
class SingleStatus(BaseResult):

    result_name = "SingleStatus"
    
    name:str
    status:Status
    
    def dump(self, _super:bool=True):
        return {**super().dump(_super), "name":self.name, "status":str(self.status)}
    
@dataclass(frozen=True)
class StatusCount(BaseResult):

    result_name = "StatusCount"
    
    success:int
    failed:int
    warning:int
    skipped:int
    num:int
    
    @classmethod
    def count(cls, _execs:list|tuple, results:list[SingleStatus]):
        counts = Counter(r.status for r in results)
        return StatusCount(
            counts[Status.success],
            counts[Status.failed],
            counts[Status.warning],
            counts[Status.skipped],
            len(_execs)
        )
    
    def dump(self, _super:bool=True):
        return {
            **super().dump(_super),
            "success":self.success,
            "failed":self.failed,
            "warning":self.warning,
            "skipped":self.skipped,
            "num":self.num
        }

    @property
    def ok(self):
        return self.failed == 0
    
@dataclass(frozen=True)
class ExceptionResult(BaseResult):
    
    exception: str | None
    traceback: str | None

    @classmethod
    def from_exception(cls, exc: Exception):
        """A failed result with the type and traceback of `exc`."""
        snapshot = traceback.TracebackException.from_exception(exc)
        return cls(snapshot.exc_type_str, "".join(snapshot.format()))

    def dump(self, _super:bool=True):
        return {**super().dump(_super), "exception":self.exception, "traceback":self.traceback}