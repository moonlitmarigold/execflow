from .base import *
from .checks import Checks

@dataclass(frozen=True)
class StepExec:

    pre_checks:Checks
    exec:tuple[Exec]
    post_check:Checks
