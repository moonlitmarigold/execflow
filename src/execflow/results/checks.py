from .base import *


@dataclass(frozen=True)
class SingleCheckResult(ExceptionResult, SingleStatus):

    result_name = "SingleCheckResult"

    @classmethod
    def from_exception(cls, name:str, exc: Exception):
        _exception = ExceptionResult.from_exception(exc)
        return cls(
            name, Status.failed,
            **_exception.dump(False)
        )

    @classmethod
    def failed(cls, name:str):
        return cls(name, Status.failed, None, None)

    @classmethod
    def success(cls, name:str):
        return cls(name, Status.success, None, None)

@dataclass(frozen=True)
class MultiCheckResult(StatusCount):

    result_name = "MultiCheckResult"

    single_checks:list[SingleCheckResult]

    @classmethod
    def count(cls, _execs:list|tuple,  results:list[SingleStatus]):
        _cls = StatusCount.count(_execs, results)
        return cls(
            **_cls.dump(False), single_checks=results
        )

    def dump(self, _super:bool=True):
        return {
            **super().dump(_super),
            "single_checks":[s.dump() for s in self.single_checks]
        }
