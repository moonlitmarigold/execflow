"""The base exec: one named piece of work with declared inputs and outputs."""

from dataclasses import dataclass
from inspect import Parameter, signature
from typing import Any, ClassVar

from pydantic import ImportString, TypeAdapter

# a class as its import path in JSON, and back
IMPORT_PATH = TypeAdapter(ImportString[type])


@dataclass(frozen=True)
class Exec:
    """One named piece of work: what it needs, what it does and what it gives back.

    Fields hold what is known when planning, `run()` arguments what is known only when running::

        @dataclass(frozen=True)
        class BuildImage(Exec):
            NEEDS = (TerminalDependency,)
            output = "image"

            tag: str

            def run(self, scope, registry, push=False):
                return f"{registry}/{self.tag}"

        BuildImage("web:1").inputs()                       -> ("scope", "registry")
        BuildImage("web:1").run(scope, registry="ghcr.io") -> "ghcr.io/web:1"

    One output name takes the return value as it is, a tuple of names takes a dict with exactly these keys::

        output = "image"             run() -> "web:1"                             => {image: "web:1"}
        output = ("image", "digest") run() -> {"image": "web:1", "digest": "ab"}  => {image: "web:1", digest: "ab"}
        output = None                run() -> anything                            => {}

    An exec only does its work: errors, timing, logging and progress belong to the engine that runs it.

    Attributes:
        NEEDS: The dependencies that `run()` reads through `scope`, as they don't show in its arguments.
        output: The name or names that the return value of `run()` is provided under, or None to drop it.
    """

    NEEDS: ClassVar[tuple[type, ...]] = ()

    output: ClassVar[str | tuple[str, ...] | None] = None

    @property
    def exec_name(self) -> str:
        """The name the exec is shown and reported under: the class name by default."""
        return type(self).__name__

    def run(self, *args: Any, **kwargs: Any) -> Any:
        """Does the work and returns its result. Subclasses must override it and name the arguments they need."""
        raise NotImplementedError(f"{type(self).__qualname__} doesn't define run()")

    def inputs(self, optional: bool = False) -> tuple[str, ...]:
        """Returns the names of the `run()` arguments that must be provided, i.e. those without a default.

        Args:
            optional: Also return the arguments with a default, as a provided value replaces the default.
        """
        return tuple(
            name for name, param in signature(self.run).parameters.items()
            if (optional or param.default is Parameter.empty)
            and param.kind not in (Parameter.VAR_POSITIONAL, Parameter.VAR_KEYWORD)
        )

    def outputs(self) -> tuple[str, ...]:
        """Returns the names that `run()` provides, always as a tuple."""
        if self.output is None:
            return ()
        return (self.output,) if isinstance(self.output, str) else tuple(self.output)

    def needs(self) -> tuple[type, ...]:
        """Returns the dependencies that must be loaded before the exec runs: its `NEEDS`."""
        return tuple(self.NEEDS)

    def named_outputs(self, result: Any) -> dict[str, Any]:
        """Returns `result`, the return value of `run()`, as the values to provide by name.

        Raises:
            TypeError: If `output` is a tuple and `result` isn't a dict.
            ValueError: If the keys of that dict aren't exactly the names in `output`.
        """
        if self.output is None or isinstance(self.output, str):
            return {name: result for name in self.outputs()}
        if not isinstance(result, dict):
            raise TypeError(f"{self.exec_name} must return a dict with {self.outputs()}, got {type(result).__name__}")
        if result.keys() != set(self.outputs()):
            # the names only: a value may be a secret
            raise ValueError(f"{self.exec_name} must return a dict with {self.outputs()}, got the keys {tuple(result)}")
        return result

    def dump(self) -> dict[str, Any]:
        """Returns the exec as JSON data, its own fields after the class and the name.

        Shape::

            {"exec": "module.ExecClass", "exec_name": exec_name, **fields}

        Raises:
            pydantic.errors.PydanticSchemaGenerationError: If pydantic doesn't know the type of a field. Such an
                exec still runs, it just can't be dumped.
        """
        fields = TypeAdapter(type(self)).dump_python(self, mode="json")
        return {"exec": IMPORT_PATH.dump_python(type(self), mode="json"), "exec_name": self.exec_name, **fields}
