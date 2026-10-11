import inspect
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, ClassVar
from enum import StrEnum, auto
import traceback

from pydantic import ImportString, TypeAdapter
from rich.text import Text

from ..dependency import Dependency, DependencyScope
from ..terminal import TerminalDependency
from ..vars import Vars


# a class as its import path in JSON, and back
IMPORT_PATH = TypeAdapter(ImportString[type])

class Status(StrEnum):
    """How a check ended; a failed check marked `warning` ends as warning."""

    success = auto()
    failed = auto()
    warning = auto()

@dataclass(frozen=True)
class ExecResult:
    """How one exec ended: its status and, when it raised, the exception type and the formatted traceback."""

    status: Status
    exception: str | None
    traceback: str | None

    @classmethod
    def from_exception(cls, exc: Exception):
        """A failed result with the type and traceback of `exc`."""
        snapshot = traceback.TracebackException.from_exception(exc)
        return cls(Status.failed, snapshot.exc_type_str, "".join(snapshot.format()))

    @classmethod
    def success(cls):
        """A successful result without an exception."""
        return cls(Status.success, None, None)

@dataclass(frozen=True)
class Exec:
    """A unit of work that a workflow runs. Execs are plain data, so a plan can be dumped to JSON.

    NEEDS lists the dependencies that must be loaded before run(). The name defaults to the class name. State for
    later execs goes into `vars`, never onto the exec.
    """

    NEEDS: ClassVar[tuple[type[Dependency], ...]] = ()

    @property
    def name(self) -> str:
        return type(self).__name__

    def run(self, scope: DependencyScope, vars: Vars):
        """Do the work with the dependencies in `scope` and the values in `vars`. Subclasses must override it."""
        raise NotImplementedError()

    def dump(self) -> dict[str, Any]:
        """The exec as JSON data: its class as an import path under "exec", then its own fields."""
        fields = TypeAdapter(type(self)).dump_python(self, mode="json")
        return {"exec": IMPORT_PATH.dump_python(type(self), mode="json"), **fields}