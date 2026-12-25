"""The shortcut that makes an exec of a function, without a class of its own."""

from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial, wraps
from inspect import signature
from pkgutil import resolve_name
from typing import Annotated, Any

from pydantic import BeforeValidator, ImportString, PlainSerializer

from .exec import Exec


def function_path(func: Callable) -> str:
    """Returns the import path of `func`, e.g. `package.module:Images.build`.

    Raises:
        ValueError: If the path doesn't lead back to `func`, e.g. for a lambda or a function inside a function.
    """
    owner = getattr(func, "__self__", None)
    # an inherited classmethod has the __qualname__ of the parent, which would load back bound to the parent
    name = f"{owner.__qualname__}.{func.__name__}" if isinstance(owner, type) else func.__qualname__
    path = f"{owner.__module__ if isinstance(owner, type) else func.__module__}:{name}"
    try:
        found = resolve_name(path)
    except (AttributeError, ImportError, ValueError):
        found = None
    if found != func:
        raise ValueError(f"{path} can't be imported back, only module-level functions and static or class methods can")
    return path


# a function as its import path in JSON, and back
FunctionPath = Annotated[
    Callable[..., Any],
    BeforeValidator(lambda value: resolve_name(value) if isinstance(value, str) else value),
    PlainSerializer(function_path, return_type=str),
]


@dataclass(frozen=True)
class FunctionExec(Exec):
    """Runs `func`, with its arguments and return value as the exec's own.

    `args` holds the arguments that are known when planning, like the fields of an exec class::

        def build(tag, registry): ...

        exec_ = FunctionExec(build, {"tag": "web:1"}, output="image")
        exec_.inputs()                 -> ("registry",)
        exec_.run(registry="ghcr.io")  -> build(tag="web:1", registry="ghcr.io")

    Any function runs, also a lambda. Only one that can be imported again can be dumped, e.g. a module-level function
    or `Images.build`, a static or class method.

    Attributes:
        func: The function to run.
        args: The arguments that are already known, by name. The injection never replaces them.
        output: The name or names that the return value is provided under, or None to drop it.
        NEEDS: The dependencies that `func` reads through `scope`.

    Raises:
        TypeError: If `func` isn't callable or doesn't take one of `args`.
    """

    func: FunctionPath
    args: dict[str, Any] = field(default_factory=dict, hash=False)
    # keyword only: the dataclass keeps the position these have in Exec, which is before `func`
    output: str | tuple[str, ...] | None = field(default=None, kw_only=True)
    NEEDS: tuple[ImportString[type], ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        if not callable(self.func):
            raise TypeError(f"func must be a function, got {self.func!r}")
        signature(self.func).bind_partial(**self.args)

    @property
    def exec_name(self) -> str:
        """The name of the function with its class, e.g. `Images.build`."""
        return self.func.__qualname__

    @property
    def run(self) -> Callable[..., Any]:
        """The function without the arguments in `args`, so `inputs()` and the injection only see the others."""
        if not self.args:
            return self.func
        call = partial(self.func, **self.args)

        @wraps(self.func)
        def run(*args, **kwargs):
            return call(*args, **kwargs)

        sig = signature(call)
        run.__signature__ = sig.replace(parameters=[p for name, p in sig.parameters.items() if name not in self.args])
        return run
