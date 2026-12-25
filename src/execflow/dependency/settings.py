"""The dependency that gives a run its settings."""

from dataclasses import dataclass
from typing import Self

from ..settings import AppSettings, CoreSettings
from ..core import Dependency, DependencyScope


@dataclass
class SettingsDependency(Dependency):
    """The core and app settings of one run, which `App` provides by name::

        scope.provide(core=Core(), app=AppSettings())
        scope.load(SettingsDependency) -> SettingsDependency(core=Core(...), app=AppSettings(...))

    The arg hooks change `app` in place, so everything that holds this dependency sees the parsed values. What a
    dependency reads in its own `load()` is only final once the args are parsed.

    Attributes:
        core: What the app is, e.g. its name and version; the args must not change it.
        app: What a run can change, e.g. the runtime or debug mode.
    """

    core: CoreSettings
    app: AppSettings

    @classmethod
    def load(cls, scope: DependencyScope, core: CoreSettings, app: AppSettings) -> Self:
        return cls(core, app)

    def exit(self):
        """Does nothing: settings hold no resources."""
