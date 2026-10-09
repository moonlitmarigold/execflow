import inspect
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar

from pydantic import ImportString, TypeAdapter
from rich.text import Text

from .dependency import Dependency, DependencyScope
from .terminal import TerminalDependency

# a class as its import path in JSON, and back
IMPORT_PATH = TypeAdapter(ImportString[type])


@dataclass(frozen=True)
class Exec:
    """A unit of work that a workflow runs. Execs are plain data, so a plan can be dumped to JSON.

    NEEDS lists the dependencies that must be loaded before run(). The name defaults to the class name.
    """

    NEEDS: ClassVar[tuple[type[Dependency], ...]] = ()

    @property
    def name(self) -> str:
        return type(self).__name__

    def run(self, scope: DependencyScope):
        """Do the work with the dependencies in `scope`. Subclasses must override it."""
        raise NotImplementedError()

    def dump(self) -> dict[str, Any]:
        """The exec as JSON data: its class as an import path under "exec", then its own fields."""
        fields = TypeAdapter(type(self)).dump_python(self, mode="json")
        return {"exec": IMPORT_PATH.dump_python(type(self), mode="json"), **fields}


@dataclass(frozen=True)
class FunctionExec(Exec):
    """Calls `owner.method(scope)`. The owner is stored as an import path, so the exec survives a JSON round trip."""

    owner: ImportString[type]
    method: str

    def __post_init__(self):
        if not isinstance(self.owner, type):
            raise TypeError(f"owner must be a class, got {self.owner!r}")
        # ImportString writes `module.__name__`, which only imports back for a module-level class
        if self.owner.__qualname__ != self.owner.__name__:
            raise TypeError(f"{self.owner.__qualname__} must be a module-level class to be stored as an import path")
        attribute = inspect.getattr_static(self.owner, self.method, None)
        if not isinstance(attribute, staticmethod | classmethod):
            raise TypeError(
                f"{self.owner.__qualname__}.{self.method} must be a staticmethod or classmethod, "
                f"got {type(attribute).__name__}"
            )

    @property
    def name(self) -> str:
        return f"{self.owner.__qualname__}.{self.method}"

    def run(self, scope: DependencyScope):
        getattr(self.owner, self.method)(scope)


@dataclass(frozen=True)
class WriteFile(Exec):
    path: Path
    content: str
    mode: int = 0o644

    def run(self, scope: DependencyScope):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.content)
        self.path.chmod(self.mode)


@dataclass(frozen=True)
class PrintResult(Exec):
    NEEDS = (TerminalDependency,)

    content: str

    def run(self, scope: DependencyScope):
        # Text, not str: rich would read "[...]" in the content as markup. print() adds the final newline itself,
        # so a content that already ends with one isn't followed by a blank line
        scope.get(TerminalDependency).result(Text(self.content.removesuffix("\n")))


@dataclass(frozen=True)
class SysExec(Exec):
    """A local command as an argv list, run in `cwd` relative to the workspace. Not wired yet: run() raises."""

    argv: tuple[str, ...]
    cwd: PurePosixPath | None = None

    def run(self, scope: DependencyScope):
        raise NotImplementedError("SysExec isn't wired yet; local commands come with the first BuildWorkflow")
