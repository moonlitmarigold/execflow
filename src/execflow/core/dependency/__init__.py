"""The dependency system: what execs depend on, and the scopes that load it in order."""

from .base import ContextVarDependency, Dependency, DependencyScope
from .injection import InjectionDependency
