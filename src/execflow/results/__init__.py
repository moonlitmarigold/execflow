"""Results of checks, execs, workflows and runtime runs, each dumpable to JSON data."""

from .base import *
from .checks import SingleCheckResult, MultiCheckResult
from .exec import ExecResult, MultiExecResult
from .workflow import WorkflowResult, RuntimeResult