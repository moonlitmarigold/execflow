from typing import ClassVar, Self

from rich.progress import BarColumn, MofNCompleteColumn, Progress, SpinnerColumn, TextColumn, TimeElapsedColumn
from rich.text import Text
from termlog import Terminal


class ProgressDisplay:
    """Live terminal view of one pipeline phase. Only Pipeline uses it; steps just log."""

    columns: ClassVar[tuple] = (
        SpinnerColumn(), TextColumn("{task.description}"), BarColumn(), MofNCompleteColumn(), TimeElapsedColumn(),
    )
    done_mark: ClassVar[Text] = Text("✓ ", style="green")
    failed_mark: ClassVar[Text] = Text("✗ ", style="red")

    def __init__(self, phase: str, total: int):
        self.phase = phase
        self.progress = Progress(*self.columns, console=Terminal.console)
        self.task = self.progress.add_task(phase, total=total)

    def __enter__(self) -> Self:
        self.progress.start()
        return self

    def __exit__(self, *exc_info):
        self.progress.stop()

    def started(self, name: str):
        self.progress.update(self.task, description=f"{self.phase}: {name}")

    def finished(self, name: str):
        self.progress.console.print(self.done_mark + name)
        self.progress.advance(self.task)

    def failed(self, name: str):
        self.progress.console.print(self.failed_mark + name)
