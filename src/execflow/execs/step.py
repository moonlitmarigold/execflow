"""Execs grouped with their checks."""

from .base import *
from .checks import Checks

@dataclass(frozen=True)
class StepExec:
    """Execs grouped with the checks meant to run before and after them; no runtime runs it yet.

    Attributes:
        pre_checks: The checks to run before the execs.
        exec: The execs, in order.
        post_check: The checks to run after the execs.
    """

    pre_checks:Checks
    exec:tuple[Exec]
    post_check:Checks
