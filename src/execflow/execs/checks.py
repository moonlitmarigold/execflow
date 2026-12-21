"""Checks that verify a workflow after its execs ran."""

from .base import *
from typing import Callable, List
import structlog
from functools import cached_property
from collections import Counter
from termlog import LogClass, debug
from ..results.checks import SingleCheckResult, MultiCheckResult
from .function import FunctionExec


@dataclass()
class InlineCheck(LogClass):
    """A check that calls `func` with the keyword arguments it is run with.

    It fails when one of `args` is missing, `func` returns something falsy or `func` raises.

    Attributes:
        args: The keyword arguments the check needs.
        func: The check; a truthy return succeeds.
        on_error: Called without arguments when `func` raises.
    """

    args:list[str]
    func:Callable
    on_error:Callable|None = None

    def __call__(self, **kwargs):
        """Runs the check with `kwargs` and returns its result."""
        error = self.on_error if self.on_error else lambda:None
        # Check if args in kwargs
        for arg in self.args:
            if arg not in kwargs:
                self.console_logger.warning(f"Inline Check: Given Argument '{arg}' is not in kwargs ({kwargs})")
                debug(f"Inline Check: Given Argument '{arg}' is not in kwargs ({kwargs})")
                return SingleCheckResult.failed(self.exec_name)
        # Run the Check function // predefine some
        # Return Check Result
        try:
            res = self.func(**kwargs)
            return SingleCheckResult.success(self.exec_name) if res else SingleCheckResult.failed(self.exec_name)
        except Exception as exe:
            error()
            return SingleCheckResult.from_exception(self.exec_name, exe)

    @cached_property
    def exec_name(self) -> str:
        """The check's name: the `__qualname__` of `func` if it has one, else its repr."""
        return getattr(self.func, "__qualname__", repr(self.func))

    def dump(self) -> dict[str, Any]:
        """Returns the check as JSON data; `func` and `on_error` are dumped as names only, so it can't load back."""
        return {
            "exec": IMPORT_PATH.dump_python(type(self), mode="json"),
            "exec_name": self.exec_name,
            "args": list(self.args),
            "func": self._callable_path(self.func),
            "on_error": self._callable_path(self.on_error) if self.on_error else None,
        }

    @staticmethod
    def _callable_path(func: Callable) -> str:
        qualname = getattr(func, "__qualname__", None)
        if qualname is None:
            return repr(func)
        return f"{func.__module__}.{qualname}"


@dataclass(frozen=True)
class ExecCheck(FunctionExec):
    """A check that calls `owner.method(scope, vars)`: a truthy return succeeds, a falsy return or a raise fails."""

    def run(self, scope: DependencyScope, vars: Vars):
        """Runs the check and returns its result; an exception becomes a failed result instead of propagating."""
        try:
            res = getattr(self.owner, self.method)(scope, vars)
            return SingleCheckResult.success(self.exec_name) if res else SingleCheckResult.failed(self.exec_name)
        except Exception as exe:
            return SingleCheckResult.from_exception(self.exec_name, exe)


@dataclass(frozen=True)
class Checks:
    """Runs a group of checks.

    Attributes:
        checks: The checks, run in order.
    """

    checks:tuple[InlineCheck|ExecCheck]
    
    def __call__(self, **kwargs):
        """Runs every check with `kwargs` and returns the results counted by status."""
        results = [c(**kwargs) for c in self.checks]
        multi_check_result = MultiCheckResult.count(self.checks, results)
        debug(f"Passed {multi_check_result.success}/{multi_check_result.num}")

        return multi_check_result


