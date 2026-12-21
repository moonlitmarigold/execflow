"""Statuses and the base results that the check, exec and workflow results build on."""

from enum import StrEnum, auto
from dataclasses import dataclass
from collections import Counter
import traceback
from typing import ClassVar


class Status(StrEnum):
    """How a check, exec or workflow ended, or `queued` while it hasn't run yet."""

    success = auto()
    failed = auto()
    warning = auto()
    skipped = auto()
    queued = auto()

@dataclass(frozen=True)
class BaseResult:
    """Base for results that dump to JSON data.

    Attributes:
        result_name: The result's kind, the first key of each dump.
    """

    result_name:ClassVar[str]

    def dump(self, _super:bool=True):
        """Returns the result as JSON data.

        Args:
            _super: If False, `result_name` is left out, so the fields fit back into the constructor.
        """
        if not _super:
            return {}
        return {"result_name":self.result_name}

@dataclass(frozen=True)
class SingleStatus(BaseResult):
    """The status of one named check or exec."""

    result_name = "SingleStatus"
    
    name:str
    status:Status
    
    def dump(self, _super:bool=True):
        """Returns the name and status as JSON data."""
        return {**super().dump(_super), "name":self.name, "status":str(self.status)}
    
@dataclass(frozen=True)
class StatusCount(BaseResult):
    """How many results succeeded, failed, warned, were skipped or are still queued, out of `num` planned."""

    result_name = "StatusCount"
    
    success:int
    failed:int
    warning:int
    skipped:int
    queued:int
    num:int
    
    @classmethod
    def count(cls, _execs:list|tuple, results:list[SingleStatus]):
        """Returns `results` counted by status, with `num` set to the number of `_execs`."""
        counts = Counter(r.status for r in results)
        return StatusCount(
            counts[Status.success],
            counts[Status.failed],
            counts[Status.warning],
            counts[Status.skipped],
            counts[Status.queued],
            len(_execs)
        )
    
    def dump(self, _super:bool=True):
        """Returns the counts as JSON data."""
        return {
            **super().dump(_super),
            "success":self.success,
            "failed":self.failed,
            "warning":self.warning,
            "skipped":self.skipped,
            "queued":self.queued,
            "num":self.num
        }

    @property
    def ok(self):
        """True when no result failed or was skipped."""
        return self.failed == 0 and self.skipped == 0
    
@dataclass(frozen=True)
class ExceptionResult(BaseResult):
    """The type and formatted traceback of a raised exception, or None for both."""
    
    exception: str | None
    traceback: str | None

    @classmethod
    def from_exception(cls, exc: Exception):
        """Returns a result with the type and traceback of `exc`."""
        snapshot = traceback.TracebackException.from_exception(exc)
        return cls(snapshot.exc_type_str, "".join(snapshot.format()))

    def dump(self, _super:bool=True):
        """Returns the exception type and traceback as JSON data."""
        return {**super().dump(_super), "exception":self.exception, "traceback":self.traceback}
