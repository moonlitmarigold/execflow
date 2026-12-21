"""The exec that asks the user to pick an option."""

from termlog import Menu

from .function import *


@dataclass(frozen=True)
class SelectExec(FunctionExec):
    """Asks the user to pick one of the options that `owner.method(scope, vars)` returns.

    The pick is stored in `vars` under `key`. The options are read when the exec runs, so they can come from
    loaded dependencies or earlier vars.

    Attributes:
        key: The var the pick is stored under.
        question: The question shown above the options.
    """

    key: str
    question: str

    def run(self, scope: DependencyScope, vars: Vars):
        options = getattr(self.owner, self.method)(scope, vars)
        vars[self.key] = Menu(self.question, options).ask()
