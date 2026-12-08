from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from contextvars import ContextVar, Token
from graphlib import TopologicalSorter
from typing import Any, ClassVar, Self

import structlog

logger = structlog.get_logger(__name__)


class Dependency:
    """Base for what execs depend on: data sources, connections or run state. Subclassing registers it by its
    import path.

    DEPENDS_ON names the dependencies a scope must load before this one.
    """

    registry: ClassVar[dict[str, type["Dependency"]]] = {}

    DEPENDS_ON: ClassVar[tuple[type["Dependency"], ...]] = ()

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        path = cls.import_path()
        if path in Dependency.registry:
            raise ValueError(f"dependency {path!r} is already registered")
        Dependency.registry[path] = cls

    @classmethod
    def import_path(cls) -> str:
        return f"{cls.__module__}.{cls.__qualname__}"

    @classmethod
    def load(cls, scope: "DependencyScope") -> Self:
        """Create the loaded dependency; everything in DEPENDS_ON is already in `scope`. Subclasses must override it."""
        raise NotImplementedError()

    def exit(self):
        """Release what load() acquired, called in reverse load order. Subclasses must override it."""
        raise NotImplementedError()


class DependencyScope:
    """The dependencies loaded for one level of a run, e.g. the whole run or one workflow. They are reachable by
    class (`scope.get(RepoDependency)`) or by class name (`scope.RepoDependency`).

    A child scope also sees its parent's dependencies and never loads them again. Leaving the scope calls exit()
    on its own dependencies in reverse load order.
    """

    def __init__(self, parent: "DependencyScope | None" = None):
        self.parent = parent
        self.loaded: dict[type[Dependency], Dependency] = {}
        self._stack = ExitStack()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def close(self):
        """Exit this scope's dependencies in reverse load order."""
        try:
            self._stack.close()
        finally:
            self.loaded.clear()

    def chain(self) -> Iterator["DependencyScope"]:
        """This scope, then its parents."""
        scope = self
        while scope is not None:
            yield scope
            scope = scope.parent

    def __contains__(self, cls: type[Dependency]) -> bool:
        return any(cls in scope.loaded for scope in self.chain())

    def get[D: Dependency](self, cls: type[D]) -> D:
        """Return the loaded instance of `cls` from this scope or a parent. Raises LookupError if it isn't loaded."""
        for scope in self.chain():
            if cls in scope.loaded:
                return scope.loaded[cls]
        raise LookupError(f"dependency {cls.__qualname__} is not loaded, loaded: {self.names()}")

    def names(self) -> list[str]:
        return sorted(cls.__name__ for scope in self.chain() for cls in scope.loaded)

    def named(self, name: str) -> type[Dependency] | None:
        """The loaded dependency class called `name`, from this scope or a parent."""
        for scope in self.chain():
            for cls in scope.loaded:
                if cls.__name__ == name:
                    return cls
        return None

    def __getattr__(self, name: str) -> Dependency:
        # __getattr__ only runs for missing attributes; before __init__ set them, chain() would recurse into it
        if "loaded" not in self.__dict__:
            raise AttributeError(name)
        cls = self.named(name)
        if cls is None:
            raise AttributeError(f"dependency {name!r} is not loaded, loaded: {self.names()}")
        return self.get(cls)

    def resolve(self, deps: Iterable[type[Dependency]]) -> list[type[Dependency]]:
        """Return `deps` and their DEPENDS_ON chains in load order, prerequisites first, leaving out what this scope
        or a parent already loaded.

        Raises:
            TypeError: A dependency is not a Dependency subclass.
            graphlib.CycleError: The DEPENDS_ON chains form a cycle.
        """
        graph: dict[type[Dependency], set[type[Dependency]]] = {}
        # first in, first out: independent dependencies load in the order they were declared
        todo = deque(deps)
        while todo:
            cls = todo.popleft()
            if not (isinstance(cls, type) and issubclass(cls, Dependency)):
                raise TypeError(f"{cls!r} is a dependency but not a Dependency subclass")
            if cls not in graph:
                graph[cls] = set(cls.DEPENDS_ON)
                todo.extend(cls.DEPENDS_ON)
        return [cls for cls in TopologicalSorter(graph).static_order() if cls not in self]

    def load[D: Dependency](self, cls: type[D]) -> D:
        """Load `cls` into this scope, or return it if this scope or a parent already has it.

        Raises:
            LookupError: Something in its DEPENDS_ON isn't loaded yet; resolve() gives the order.
            ValueError: A different loaded dependency has the same class name, so `scope.<name>` would be ambiguous.
        """
        if cls in self:
            return self.get(cls)
        missing = [dep.__qualname__ for dep in cls.DEPENDS_ON if dep not in self]
        if missing:
            raise LookupError(f"{cls.__qualname__} needs {missing} loaded first")
        same_name = self.named(cls.__name__)
        if same_name is not None:
            raise ValueError(f"{cls.import_path()} and {same_name.import_path()} are both called {cls.__name__!r}")

        obj = cls.load(self)
        self._stack.callback(self._exit, obj)
        self.loaded[cls] = obj
        logger.info("dependency_loaded", dependency=cls.import_path())
        return obj

    def load_all(self, deps: Iterable[type[Dependency]]):
        """Load `deps` and their DEPENDS_ON chains, prerequisites first."""
        for cls in self.resolve(deps):
            self.load(cls)

    @staticmethod
    def _exit(obj: Dependency):
        obj.exit()
        logger.info("dependency_exited", dependency=type(obj).import_path())


class ContextVarDependency(Dependency):
    """Base for a dependency whose value lives in a ContextVar while it's loaded, so code that has no scope at hand
    can read it, e.g. a pydantic validator while the CLI is parsed.

    A subclass sets `var` and overrides create(). The reset token stays on the loaded instance, so exit() restores
    exactly what load() replaced.
    """

    var: ClassVar[ContextVar]

    def __init__(self, value: Any, token: Token):
        self.value = value
        self.token = token

    @classmethod
    def create(cls, scope: DependencyScope) -> Any:
        """Build the value to set while the dependency is loaded. Subclasses must override it."""
        raise NotImplementedError()

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        value = cls.create(scope)
        return cls(value, cls.var.set(value))

    def exit(self):
        self.var.reset(self.token)

    @classmethod
    def current(cls) -> Any:
        """The value while the dependency is loaded. Raises LookupError otherwise."""
        try:
            return cls.var.get()
        except LookupError:
            raise LookupError(f"{cls.__qualname__} is not loaded: load it in a DependencyScope first") from None
