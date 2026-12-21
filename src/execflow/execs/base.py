"""The base exec and the import-path adapter that stores exec classes in JSON."""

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

@dataclass(frozen=True)
class Exec:
    """A unit of work that a workflow runs, kept as plain data so a plan can be dumped to JSON.

    State for later execs goes into `vars`, never onto the exec.

    Attributes:
        NEEDS: The dependencies that must be loaded before `run()`.
    """

    NEEDS: ClassVar[tuple[type[Dependency], ...]] = ()

    @property
    def exec_name(self) -> str:
        """The name the exec is shown and reported under: the class name by default."""
        return type(self).__name__

    def run(self, scope: DependencyScope, vars: Vars):
        """Does the work with the dependencies in `scope` and the values in `vars`. Subclasses must override it."""
        raise NotImplementedError()

    def dump(self) -> dict[str, Any]:
        """Returns the exec as JSON data, its own fields after the class and the name.

        Shape::

            {"exec": "module.ExecClass", "exec_name": exec_name, **fields}
        """
        fields = TypeAdapter(type(self)).dump_python(self, mode="json")
        return {"exec": IMPORT_PATH.dump_python(type(self), mode="json"), "exec_name": self.exec_name, **fields}