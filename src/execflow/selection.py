from dataclasses import dataclass
from typing import Self

from termlog import Menu

from .dependency import Dependency, DependencyScope
from .execs import FunctionExec


class Selections(Dependency):
    """What the user picked in SelectExecs, by key, for the execs that run after them.

    Picks last as long as the scope that loaded this: add it to RUN_DEPENDENCIES to keep them across workflows,
    otherwise they end with their workflow.
    """

    def __init__(self):
        self.picks: dict[str, str] = {}

    @classmethod
    def load(cls, scope: DependencyScope) -> Self:
        return cls()

    def exit(self):
        pass

    def __getitem__(self, key: str) -> str:
        try:
            return self.picks[key]
        except KeyError:
            raise LookupError(f"nothing was picked for {key!r} yet, picked: {sorted(self.picks)}") from None

    def __setitem__(self, key: str, option: str):
        self.picks[key] = option


@dataclass(frozen=True)
class SelectExec(FunctionExec):
    """Asks the user to pick one of the options that `owner.method(scope)` returns, and stores the pick in
    Selections under `key`. The options are read when the exec runs, so they can come from loaded dependencies."""

    NEEDS = (Selections,)

    key: str
    question: str

    def run(self, scope: DependencyScope):
        options = getattr(self.owner, self.method)(scope)
        scope.get(Selections)[self.key] = Menu(self.question, options).ask()
