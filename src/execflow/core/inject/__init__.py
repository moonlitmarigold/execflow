"""Fills function arguments by name from the values of the current run."""

from .base import InjectionSystem, inject_args, resolve_name
from .error import ArgumentNotLoaded, InjectionDependencyNotLoaded
