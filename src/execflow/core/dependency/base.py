"""Dependencies that execs need and the scopes that load them in order."""

from collections import deque
from collections.abc import Iterable, Iterator
from contextlib import ExitStack
from contextvars import ContextVar, Token
from functools import wraps
from graphlib import TopologicalSorter
from typing import Any, ClassVar, Self

from wide_events import LogEvent, log_event

from ..inject import InjectionSystem, inject_args


class DependencyEvent(LogEvent):
    """Which dependency an event of a scope is about: `{dependency: {name: "module.QualName"}}`."""

    namespace = "dependency"
    use_namespace_on_write = True


class Dependency:
    """Base for what execs depend on: data sources, connections or run state.

    Subclassing registers the class in `registry` under its import path. `load()` takes the scope first; its other
    arguments are filled by name from the `InjectionSystem`, also when it is called through `super()`::

        class Repo(Dependency):
            @classmethod
            def load(cls, scope, repo_url, branch="main"): ...

        InjectionSystem: {repo_url: "git@host:app"}
        scope.load(Repo) -> Repo.load(scope, repo_url="git@host:app")

    Attributes:
        registry: Every subclass by its import path.
        DEPENDS_ON: The dependencies a scope must load before this one.
        use_injection_system: Whether the arguments of `load()` are injected; False calls it as it is written.

    Raises:
        ValueError: If a subclass with the same import path is already registered.
    """

    registry: ClassVar[dict[str, type["Dependency"]]] = {}

    DEPENDS_ON: ClassVar[tuple[type["Dependency"], ...]] = ()

    use_injection_system: ClassVar[bool] = True

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._inject_into("load")
        path = cls.import_path()
        if path in Dependency.registry:
            raise ValueError(f"dependency {path!r} is already registered")
        Dependency.registry[path] = cls

    @classmethod
    def _inject_into(cls, name: str):
        """Replaces the classmethod `name` that this class defines with one whose arguments are injected."""
        method = cls.__dict__.get(name)
        if not isinstance(method, classmethod):
            return  # inherited, so the class that defines it already did this
        plain, injected = method.__func__, inject_args(method.__func__)

        @wraps(plain)
        def call(owner, *args, **kwargs):
            # read per call: a subclass can switch the injection off for a method it inherits
            func = injected if owner.use_injection_system else plain
            return func(owner, *args, **kwargs)

        setattr(cls, name, classmethod(call))

    @classmethod
    def import_path(cls) -> str:
        """Returns the class as `module.QualName`, its key in `registry`."""
        return f"{cls.__module__}.{cls.__qualname__}"

    @classmethod
    def load(cls, scope: "DependencyScope") -> Self:
        """Returns the loaded dependency; `DEPENDS_ON` is already in `scope`. Subclasses must override it."""
        raise NotImplementedError()

    def exit(self):
        """Releases what `load()` acquired; called in reverse load order. Subclasses must override it."""
        raise NotImplementedError()


class DependencyScope:
    """The dependencies loaded for one level of a run, e.g. the whole run or one workflow.

    They are reachable by class (`scope.get(RepoDependency)`) or by class name (`scope.RepoDependency`). A child
    scope also sees its parent's dependencies and never loads them again. Leaving the scope calls `exit()` on its
    own dependencies in reverse load order.

    Attributes:
        parent: The scope this one reads through to, or None for the run scope.
        loaded: This scope's own dependencies by class, in load order.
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
        """Exits this scope's dependencies in reverse load order and empties `loaded`."""
        try:
            self._stack.close()
        finally:
            self.loaded.clear()

    def chain(self) -> Iterator["DependencyScope"]:
        """Yields this scope, then its parents up to the run scope."""
        scope = self
        while scope is not None:
            yield scope
            scope = scope.parent

    def __contains__(self, cls: type[Dependency]) -> bool:
        return any(cls in scope.loaded for scope in self.chain())

    def get[D: Dependency](self, cls: type[D]) -> D:
        """Returns the loaded instance of `cls` from this scope or a parent.

        Raises:
            LookupError: If `cls` isn't loaded.
        """
        for scope in self.chain():
            if cls in scope.loaded:
                return scope.loaded[cls]
        raise LookupError(f"dependency {cls.__qualname__} is not loaded, loaded: {self.names()}")

    def names(self) -> list[str]:
        """Returns the sorted class names of the dependencies loaded here and in the parents."""
        return sorted(cls.__name__ for scope in self.chain() for cls in scope.loaded)

    def named(self, name: str) -> type[Dependency] | None:
        """Returns the loaded dependency class called `name` from this scope or a parent, or None."""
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
        """Returns `deps` and their `DEPENDS_ON` chains in load order, prerequisites first.

        What this scope or a parent already loaded is left out.

        Raises:
            TypeError: If a dependency is not a `Dependency` subclass.
            graphlib.CycleError: If the `DEPENDS_ON` chains form a cycle.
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
        """Loads `cls` into this scope and returns it, or returns it if this scope or a parent already has it.

        Raises:
            LookupError: If something in its `DEPENDS_ON` isn't loaded yet; `resolve()` gives the order.
                Also if `cls.load()` needs an argument that the `InjectionSystem` has no value for.
            ValueError: If a different loaded dependency has the same class name, so `scope.<name>` would be
                ambiguous.
        """
        if cls in self:
            return self.get(cls)
        missing = [dep.__qualname__ for dep in cls.DEPENDS_ON if dep not in self]
        if missing:
            raise LookupError(f"{cls.__qualname__} needs {missing} loaded first")
        same_name = self.named(cls.__name__)
        if same_name is not None:
            raise ValueError(f"{cls.import_path()} and {same_name.import_path()} are both called {cls.__name__!r}")

        obj = self.load_dependency(cls)
        self._stack.callback(self.exit_dependency, obj)
        self.loaded[cls] = obj
        return obj

    @log_event
    def load_dependency[D: Dependency](self, cls: type[D]) -> D:
        """Returns `cls`, loaded in a log event of its own, which nests into the event of an exec that loads it."""
        DependencyEvent.set(name=cls.import_path())
        return cls.load(self)

    def provide(self, /, **values: Any):
        """Stores `values` for injection by name; a name that is already stored is replaced.

        Loads the `InjectionDependency` into this scope if neither it nor a parent has it::

            scope.provide(repo_url="git@host:app")
            scope.load(Repo) -> Repo.load(scope, repo_url="git@host:app")

        The store is shared: what a child scope provides stays until the scope that loaded the store closes.
        """
        # imported here: injection.py builds on this module
        from .injection import InjectionDependency

        self.load(InjectionDependency)
        # not InjectionSystem.set(): it would drop None and merge a dict into the one already stored
        InjectionSystem.get().update(values)

    def load_all(self, deps: Iterable[type[Dependency]]):
        """Loads `deps` and their `DEPENDS_ON` chains, prerequisites first."""
        for cls in self.resolve(deps):
            self.load(cls)

    @staticmethod
    @log_event
    def exit_dependency(obj: Dependency):
        """Exits `obj` in a log event of its own."""
        DependencyEvent.set(name=type(obj).import_path())
        obj.exit()


class ContextVarDependency(Dependency):
    """Base for a dependency whose value lives in a `ContextVar` while it's loaded.

    So code that has no scope at hand can read it with `current()`, e.g. a pydantic validator while the CLI is
    parsed. A subclass sets `var` and overrides `create()`, whose arguments are injected like those of `load()`.
    The reset token stays on the loaded instance, so `exit()` restores exactly what `load()` replaced.

    Attributes:
        var: The context variable that holds the value while the dependency is loaded.
        value: The value `create()` built.
        token: The token that resets `var` on exit.
    """

    var: ClassVar[ContextVar]

    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)
        cls._inject_into("create")

    def __init__(self, value: Any, token: Token):
        self.value = value
        self.token = token

    @classmethod
    def create(cls, scope: DependencyScope) -> Any:
        """Returns the value to set while the dependency is loaded. Subclasses must override it."""
        raise NotImplementedError()

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        value = cls.create(scope)
        return cls(value, cls.var.set(value))

    def exit(self):
        self.var.reset(self.token)

    @classmethod
    def current(cls) -> Any:
        """Returns the value while the dependency is loaded.

        Raises:
            LookupError: If the dependency isn't loaded.
        """
        try:
            return cls.var.get()
        except LookupError:
            raise LookupError(f"{cls.__qualname__} is not loaded: load it in a DependencyScope first") from None
