from .base import *
from typing import Callable, List
from enum import StrEnum, auto
import structlog
from functools import cached_property
from collections import Counter

logger = structlog.get_logger(__name__)

class Status(StrEnum):
    """How a check ended; a failed check marked `warning` ends as warning."""

    success = auto()
    failed = auto()
    warning = auto()


@dataclass(frozen=True)
class SingleCheckResult:
    """The outcome of one check, under its function's name."""

    name:str
    status:Status

@dataclass(frozen=True)
class MultiCheckResult:
    """How many checks succeeded, failed or warned, with each check's result."""

    success:int
    failed:int
    warning:int

    single_checks: list[SingleCheckResult]


@dataclass
class InlineCheck:
    """A check that calls `func` with the keyword arguments it is run with.

    It fails when one of `args` is missing, `func` returns something falsy or `func` raises; a failure becomes a
    warning when `warning` is set. `on_error`, a callable or a message to log, runs only when `func` raises.
    """

    args:list[str]
    func:Callable
    on_error:Callable|str

    verbose:bool = False
    warning:bool = False

    def __call__(self, **kwargs):
        """Run the check with `kwargs` and return its result."""
        error = self.on_error if not isinstance(self.on_error, str) else lambda:self.log(Status.failed, self.on_error)
        # Check if args in kwargs
        for arg in self.args:
            if arg not in kwargs:
                self.log(
                    self.return_failed,
                    f"Given Argument '{arg}' is not in kwargs ({kwargs})"
                )
                return SingleCheckResult(self.func_name, self.return_failed)
        # Run the Check function // predefine some
        # Return Check Result
        try:
            res = self.func(**kwargs)
            status = Status.success if res else self.return_failed
        except Exception:
            status = self.return_failed
            error()
            raise
        finally:
            return SingleCheckResult(self.func_name, status)



    @staticmethod
    def _log(status:Status, verbose:bool, message:str, kwargs):
        if status == Status.failed:
            logger.error(message, **kwargs)
        elif status == Status.warning:
            logger.warning(message, **kwargs)
        elif verbose:
            logger.info(message, **kwargs)

    @cached_property
    def return_failed(self) -> Status:
        """The status a failed check gets: warning when `warning` is set, else failed."""
        if self.warning:
            return Status.warning
        else:
            return Status.failed

    def log(self, status:Status, message:str, kwargs=None):
        """Log `message` at the level of `status`; a success is only logged when `verbose` is set."""
        self._log(
            status,
            self.verbose,
            message,
            kwargs if kwargs else {}
        )

    @cached_property
    def func_name(self):
        """The check's name: the `name` attribute of `func` if it has one, else its repr."""
        return getattr(self.func, "name", repr(self.func))


@dataclass(frozen=True)
class ExecCheck(Exec):

    ...

@dataclass
class Checks:
    """Runs a group of checks."""

    @staticmethod
    def run_all(checks:List[InlineCheck|ExecCheck], **kwargs):
        """Run every check with `kwargs` and count the results by status."""
        success, failed, warning = (0, 0, 0)

        results = [check(**kwargs) for check in checks]
        counts = Counter(r.status for r in results)

        return MultiCheckResult(
            counts[Status.success],
            counts[Status.failed],
            counts[Status.warning],
            results
        )


