from .base import *
from .checks import Checks

@dataclass(frozen=True)
class StepExec:
    """Execs grouped with the checks meant to run before and after them; no runtime runs it yet."""

    pre_checks:Checks
    exec:tuple[Exec]
    post_check:Checks
