"""The dependency that keeps the injection system open for a scope."""

from typing import Self

from ..inject import InjectionSystem
from .base import Dependency, DependencyScope


class InjectionDependency(Dependency):
    """Keeps the `InjectionSystem` open while it's loaded; `DependencyScope.provide()` loads it when needed.

    Attributes:
        system: The opened store, which `exit()` drops with everything provided to it.
    """

    use_injection_system = False

    def __init__(self, system: InjectionSystem):
        self.system = system

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        return cls(InjectionSystem.init())

    def exit(self):
        self.system.drop()
