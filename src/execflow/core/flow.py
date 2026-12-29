"""Flows: execs made of other execs, which decide what runs next."""

from collections.abc import Generator
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter
from typing import Annotated, Any, Protocol

from pydantic import PlainSerializer

from .exec import Exec

# a step in JSON, with the fields of its own class instead of only those of Exec
Step = Annotated[Exec, PlainSerializer(lambda step: step.dump())]


class StepResult(Protocol):
    """What a flow reads from the result of a step."""

    @property
    def ok(self) -> bool:
        """Whether the step worked."""


@dataclass(frozen=True)
class Flow(Exec):
    """An exec made of steps, which are execs or other flows. The base of `Sequence` and `Group`.

    A flow only decides what runs next, an engine runs it. `flow()` yields the steps to start now and gets back the
    step that finished next, with its result::

        steps = flow.flow()
        next(steps)               -> (Build(), Lint())    start both
        steps.send((Lint(), ok))  -> ()                   nothing new, Build() still runs
        steps.send((Build(), ok)) -> (Push(),)
        steps.send((Push(), ok))  -> StopIteration(True)  the flow is ok

    The engine must send back the same object that was yielded, and runs the hooks around it::

        steps ok     -> on_verify -> on_teardown
        steps failed ->              on_teardown

    Seen from outside, a flow has inputs and outputs like any exec, both collected from its steps: its `inputs()` are
    what no step inside provides, its `outputs()` everything the body provides.

    Attributes:
        name: The name it is shown and reported under. None uses the class name.
        body: The steps.
        on_verify: The checks that run after the steps, only if the steps were ok. They run as a `Group`, so a failed
            one doesn't stop the others; nest a `Sequence` where it should.
        on_teardown: The steps that run last, also after a failure.

    Raises:
        TypeError: If `body`, `on_verify` or `on_teardown` isn't a tuple of execs.
    """

    name: str | None = None
    body: tuple[Step, ...] = ()
    on_verify: tuple[Step, ...] = field(default=(), kw_only=True)
    on_teardown: tuple[Step, ...] = field(default=(), kw_only=True)

    def __post_init__(self):
        for attr in ("body", "on_verify", "on_teardown"):
            steps = getattr(self, attr)
            if not isinstance(steps, tuple):
                raise TypeError(f"{attr} of {self.exec_name} must be a tuple of execs, got {steps!r}")
            for step in steps:
                if not isinstance(step, Exec):
                    raise TypeError(f"{attr} of {self.exec_name} must hold execs from execflow.core, got {step!r}")
        if self.on_verify:
            # raises now for checks that can't form a group, not only after the body ran
            self.verify_group()

    @property
    def exec_name(self) -> str:
        """The `name`, or the class name without one."""
        return self.name or super().exec_name

    @property
    def output(self) -> tuple[str, ...]:
        """The names that the steps of the body provide, each once. Those of the hooks stay inside."""
        return tuple(dict.fromkeys(name for step in self.body for name in step.outputs()))

    def run(self, *args: Any, **kwargs: Any) -> Any:
        """Always raises, as a flow has no work of its own: an engine runs the steps that `flow()` yields."""
        raise NotImplementedError(f"{self.exec_name} is a flow, only an engine can run it")

    def flow(self) -> Generator[tuple[Exec, ...], tuple[Exec, StepResult], bool]:
        """Yields the steps to start now, takes a finished step with its result and returns whether the flow is ok.

        Subclasses must override it.
        """
        raise NotImplementedError(f"{type(self).__qualname__} doesn't define flow()")

    def verify_group(self) -> "Group":
        """Returns the checks in `on_verify` as the group that the engine runs.

        Raises:
            ValueError: If two checks provide the same output, or if checks wait for each other.
        """
        return Group("verify", self.on_verify)

    def ordered(self) -> tuple[Exec, ...]:
        """Returns the steps of the body in an order they could run in one by one."""
        return self.body

    def inputs(self, optional: bool = False) -> tuple[str, ...]:
        """Returns the names that must be provided from outside, i.e. that no earlier step provides.

        The hooks count too::

            Sequence("deploy", (Build(), Push()), on_teardown=(Notify(),))

            Build:  registry -> image
            Push:   image    ->
            Notify: channel  ->
            inputs()         -> ("registry", "channel")

        Args:
            optional: Also return the inputs that have a default.
        """
        provided, needed = set(), {}
        for step in (*self.ordered(), *self.verify_group().ordered(), *self.on_teardown):
            needed.update(dict.fromkeys(name for name in step.inputs(optional) if name not in provided))
            provided.update(step.outputs())
        return tuple(needed)

    def needs(self) -> tuple[type, ...]:
        """Returns the `NEEDS` of the flow and of all its steps, each once, also those of nested flows and hooks::

            Sequence("deploy", (Build(), Group("ship", (Push(),))), on_teardown=(Notify(),))

            Build:  NEEDS = (Repo,)
            Push:   NEEDS = (Repo, Registry)
            Notify: NEEDS = (Mail,)
            needs()      -> (Repo, Registry, Mail)

        Only what the steps declare: the `DEPENDS_ON` chains are followed by `DependencyScope.load_all()`.
        """
        steps = (*self.body, *self.on_verify, *self.on_teardown)
        return tuple(dict.fromkeys((*super().needs(), *(need for step in steps for need in step.needs()))))


@dataclass(frozen=True)
class Sequence(Flow):
    """Runs its steps strictly one after another. After a failed step, none of the later ones run::

        Sequence("deploy", (Build(), Push(), Restart()))

        Build ok -> Push FAILED -> Restart never starts
    """

    def flow(self) -> Generator[tuple[Exec, ...], tuple[Exec, StepResult], bool]:
        """Yields one step at a time and returns False at the first that failed."""
        for step in self.body:
            _, result = yield (step,)
            if not result.ok:
                return False
        return True


@dataclass(frozen=True)
class Group(Flow):
    """Runs each step as soon as the steps it depends on are ok, so independent steps may run at the same time.

    A step depends on the steps that provide its inputs, and on those named in `after`::

        Group("release", (Build(), Push(), Migrate(), Restart()), after={"Restart": ("Push", "Migrate")})

        Build:   registry -> image     starts at once
        Migrate:                       starts at once
        Push:    image    ->           waits for Build
        Restart:                       waits for Push and Migrate

    After a failed step, the steps that depend on it never start, directly or through others. The rest still run,
    and the group isn't ok.

    Attributes:
        after: The names of the steps that a step waits for, by its own name. For steps that share no value.

    Raises:
        ValueError: If `after` has a name that no step or more than one step has, if two steps provide the same
            output, or if steps wait for each other.
    """

    after: dict[str, str | tuple[str, ...]] = field(default_factory=dict, hash=False, kw_only=True)

    def __post_init__(self):
        super().__post_init__()
        try:
            self.ordered()
        except CycleError as error:
            # graphlib lists each step before the one that waits for it
            names = " -> ".join(self.body[index].exec_name for index in error.args[1])
            raise ValueError(f"steps of {self.exec_name} wait for each other: {names}") from None

    def graph(self) -> dict[int, set[int]]:
        """Returns the steps each step waits for, as positions in the body, e.g. `{0: set(), 1: {0}}`.

        Positions, as two steps may be equal or share a name.
        """
        providers = {}
        for index, step in enumerate(self.body):
            for name in step.outputs():
                if name in providers:
                    raise ValueError(
                        f"{self.body[providers[name]].exec_name} and {step.exec_name} in {self.exec_name} both "
                        f"provide {name!r}, so it isn't clear which one the other steps get"
                    )
                providers[name] = index

        graph = {
            index: {providers[name] for name in step.inputs(optional=True) if name in providers} - {index}
            for index, step in enumerate(self.body)
        }
        for name, others in self.after.items():
            others = (others,) if isinstance(others, str) else others
            graph[self._position(name)].update(self._position(other) for other in others)
        return graph

    def _position(self, name: str) -> int:
        """Returns the position in the body of the one step called `name`."""
        names = [step.exec_name for step in self.body]
        if names.count(name) != 1:
            raise ValueError(
                f"after of {self.exec_name} needs exactly one step called {name!r}, found {names.count(name)} in {names}"
            )
        return names.index(name)

    def ordered(self) -> tuple[Exec, ...]:
        """Returns the steps with every step after those it waits for."""
        return tuple(self.body[index] for index in TopologicalSorter(self.graph()).static_order())

    def flow(self) -> Generator[tuple[Exec, ...], tuple[Exec, StepResult], bool]:
        """Yields the steps whose dependencies are done and returns whether every step ran and was ok.

        It yields an empty tuple while the running steps don't release a new one.
        """
        graph = self.graph()
        sorter = TopologicalSorter(graph)
        sorter.prepare()
        running, not_ok = [], set()
        while True:
            start = []
            # a step that is left out may release the next one, which is then left out too
            while ready := sorter.get_ready():
                for index in ready:
                    if graph[index] & not_ok:
                        not_ok.add(index)
                        sorter.done(index)
                    else:
                        start.append(index)
            running += sorted(start)
            if not running:
                return not not_ok

            step, result = yield tuple(self.body[index] for index in sorted(start))
            # `is`, as steps can be equal; the same object twice has the same dependencies, so either position fits
            index = next(index for index in running if self.body[index] is step)
            running.remove(index)
            if not result.ok:
                not_ok.add(index)
            sorter.done(index)
