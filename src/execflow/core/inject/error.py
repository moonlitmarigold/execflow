"""Errors raised when an argument can't be injected."""

from collections.abc import Iterable


class InjectionDependencyNotLoaded(LookupError):
    """Raised when a value is read while no `InjectionSystem` is open."""

    def __init__(self):
        super().__init__("the injection system is not open: call scope.provide() or load the InjectionDependency first")


class ArgumentNotLoaded(LookupError):
    """Raised when the open `InjectionSystem` has no value for an argument.

    Attributes:
        name: The argument without a value.
    """

    def __init__(self, name: str, loaded: Iterable[str] = ()):
        self.name = name
        # the names only: a value may be a secret
        super().__init__(f"no value for argument {name!r}, loaded: {sorted(loaded)}")
