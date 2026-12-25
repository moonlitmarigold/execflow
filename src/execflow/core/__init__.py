"""The base that engines, runtimes and the app are built on; it imports nothing from the rest of execflow."""

from .dependency import ContextVarDependency, Dependency, DependencyScope, InjectionDependency
from .inject import ArgumentNotLoaded, InjectionDependencyNotLoaded, InjectionSystem, inject_args, resolve_name
