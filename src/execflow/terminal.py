"""The terminal dependency that execs print messages and results through."""

from rich.console import Console, RenderableType
from wide_events.terminal import Terminal

from .core import Dependency, DependencyScope


class TerminalDependency(Dependency):
    """Terminal output for execs: messages go to stderr right away, results to stdout when the run exits.

    Attributes:
        output: The console that `exit()` prints the results to.
        results: The renderables queued by `result()`, in order.
    """

    def __init__(self, output:Console):
        self.output = output
        self.results:list[RenderableType] = []

    @classmethod
    def load(cls, scope:DependencyScope) -> "TerminalDependency":
        # soft_wrap: when stdout is a file, rich would otherwise hard-wrap results at 80 columns
        return cls(Console(soft_wrap=True))

    def print(self, *renderables:RenderableType):
        """Shows `renderables` on the shared stderr console now."""
        Terminal.console.print(*renderables)

    def result(self, *renderables:RenderableType):
        """Queues `renderables` for stdout; `exit()` prints them in order."""
        self.results.extend(renderables)

    def exit(self):
        # written after the execs, so results never mix with the live progress display and stdout stays pipeable
        for renderable in self.results:
            self.output.print(renderable)
