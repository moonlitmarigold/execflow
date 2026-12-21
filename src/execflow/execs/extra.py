"""Execs for printing results and running local commands."""

from .base import *

@dataclass(frozen=True)
class PrintResult(Exec):
    """Queues `content` for stdout as is; TerminalDependency prints it when the run exits."""
    NEEDS = (TerminalDependency,)

    content: str

    def run(self, scope: DependencyScope, vars: Vars):
        # Text, not str: rich would read "[...]" in the content as markup. print() adds the final newline itself,
        # so a content that already ends with one isn't followed by a blank line
        scope.get(TerminalDependency).result(Text(self.content.removesuffix("\n")))


@dataclass(frozen=True)
class SysExec(Exec):
    """A local command as an argv list, run in `cwd` relative to the workspace.

    Not wired yet: `run()` raises `NotImplementedError`.
    """

    argv: tuple[str, ...]
    cwd: PurePosixPath | None = None

    def run(self, scope: DependencyScope, vars: Vars):
        raise NotImplementedError("SysExec isn't wired yet; local commands come with the first BuildWorkflow")
