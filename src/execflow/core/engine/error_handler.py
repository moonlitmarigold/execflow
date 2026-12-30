"""The layer that sees the errors no result was made of, and the handler for them; both do nothing yet."""

from collections.abc import Callable
from typing import TYPE_CHECKING

from wide_events.results import ExecResult, MultiResult

from .info import ExecInfo
from .layer import Layer

if TYPE_CHECKING:
    from .base import BaseEngine


class ErrorLayer(Layer):
    """Sees every exception that leaves the other layers, and raises it again.

    Those of `run()` don't get here, as the engine already turned them into a failed result.
    """

    def wrap_run(self, get_result:Callable, info:ExecInfo) -> ExecResult | MultiResult:
        """Returns the result of the next layer; passes an exception to `handle_exception_on_stacks()` first."""
        try:
            return get_result(info)
        except Exception as ex:
            self.handle_exception_on_stacks(info, ex, info.stacks)
            # TODO: Finish when there is an exact vision on what to do
            raise

    @staticmethod
    def handle_exception_on_stacks(info:ExecInfo, exception:Exception, stacks:list[Layer]):
        pass


class ErrorHandler:
    """Decides what happens after an error; not built yet."""

    def __init__(self, engine:"BaseEngine"):
        self.engine = engine
