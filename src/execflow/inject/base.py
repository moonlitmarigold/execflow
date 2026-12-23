"""The store of injectable values and the decorator that fills arguments from it."""

from collections.abc import Callable
from functools import wraps
from inspect import Parameter, signature
from typing import Any

from wide_events import LogEvent
from wide_events.context import ContextDict
from wide_events.event import LogContext

from .error import ArgumentNotLoaded, InjectionDependencyNotLoaded

InjectionSystem = ContextDict.new("injection_system")

# these can't be passed by keyword under their own name
NOT_INJECTED = (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD, Parameter.POSITIONAL_ONLY)


def resolve_name(name: str) -> Any:
    """Returns the value stored under `name` in the open `InjectionSystem`.

    Raises:
        InjectionDependencyNotLoaded: If no `InjectionSystem` is open.
        ArgumentNotLoaded: If nothing is stored under `name`.
    """
    if not InjectionSystem.is_init():
        raise InjectionDependencyNotLoaded()
    values = InjectionSystem.get()
    if name not in values:
        raise ArgumentNotLoaded(name, values)
    return values[name]


def inject_args(func: Callable) -> Callable:
    """Returns `func` with the arguments a call leaves out filled by name from the `InjectionSystem`.

    A passed argument wins over a stored value, and a stored value wins over a default. Inside a `log_event` the
    names of the filled arguments are written to the event, never their values::

        @inject_args
        def deploy(image, tag="latest"): ...

        InjectionSystem: {image: "web"}
        deploy()         -> deploy(image="web"), event: {injected: {"deploy": ["image"]}}
        deploy("api")    -> deploy("api"),       event: unchanged

    Under `@staticmethod` or `@classmethod`, put `@inject_args` below them. A call of the returned function raises
    what `resolve_name()` raises when an argument without a default has no value.
    """
    sig = signature(func)

    @wraps(func)
    def wrap(*args, **kwargs):
        given = sig.bind_partial(*args, **kwargs).arguments
        injected = {}
        for name, param in sig.parameters.items():
            if name in given or param.kind in NOT_INJECTED:
                continue
            try:
                injected[name] = resolve_name(name)
            except LookupError:
                if param.default is Parameter.empty:
                    raise
        if injected and LogContext.is_init():
            # the names only: a value may be a secret; by function, so calls in one event don't overwrite each other
            LogEvent.set(injected={func.__qualname__: list(injected)})
        return func(*args, **kwargs, **injected)

    return wrap
