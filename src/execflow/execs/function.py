"""The exec that calls a static or class method by its import path."""

from .base import *

@dataclass(frozen=True)
class FunctionExec(Exec):
    """Calls `owner.method(scope, vars)`.

    The owner is stored as an import path, so the exec survives a JSON round trip.

    Attributes:
        owner: A module-level class.
        method: The name of a staticmethod or classmethod on `owner`.

    Raises:
        TypeError: If `owner` isn't a module-level class or `method` isn't a staticmethod or classmethod.
    """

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
    def exec_name(self) -> str:
        return f"{self.owner.__qualname__}.{self.method}"

    def run(self, scope: DependencyScope, vars: Vars):
        getattr(self.owner, self.method)(scope, vars)