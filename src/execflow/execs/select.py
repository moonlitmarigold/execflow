from termlog import Menu

from .function import *


@dataclass(frozen=True)
class SelectExec(FunctionExec):
    """Asks the user to pick one of the options that `owner.method(scope, vars)` returns, and stores the pick in
    `vars` under `key`. The options are read when the exec runs, so they can come from loaded dependencies or
    earlier vars."""

    key: str
    question: str

    def run(self, scope: DependencyScope, vars: Vars):
        options = getattr(self.owner, self.method)(scope, vars)
        vars[self.key] = Menu(self.question, options).ask()
