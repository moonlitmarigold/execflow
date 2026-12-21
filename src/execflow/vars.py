"""Values that execs leave for later execs and workflows."""

from collections import ChainMap
from typing import Any, Self

import structlog

logger = structlog.get_logger(__name__)


class Vars:
    """Values that execs leave for the execs after them, by key.

    The run owns one `Vars`. Each workflow writes into its own layer from `child()` and reads through to the
    run's values; `publish()` merges the layer into the run once the workflow is done. So a workflow sees what
    its earlier execs wrote, plus what the workflows it runs `Workflow.after()` published, no matter how
    workflows run in parallel. Reading a key that isn't set raises `LookupError`.

    Attributes:
        values: The layers, newest first; writes go into the first one.
    """

    def __init__(self, values: ChainMap[str, Any] | None = None):
        self.values = values if values is not None else ChainMap()

    def __getitem__(self, key: str) -> Any:
        try:
            return self.values[key]
        except KeyError:
            raise LookupError(f"no var {key!r} is set yet, set: {sorted(self.values)}") from None

    def __setitem__(self, key: str, value: Any):
        self.values[key] = value
        # the key only: a value may be a secret
        logger.info("var_set", key=key)

    def __contains__(self, key: str) -> bool:
        return key in self.values

    def child(self) -> Self:
        """Returns a layer for one workflow: reads fall through to these values, writes stay in the layer."""
        return type(self)(self.values.new_child())

    def publish(self, child: "Vars"):
        """Merges what `child` wrote into these values, so the workflows that run after it can read them."""
        own = child.values.maps[0]
        self.values.update(own)
        logger.info("vars_published", keys=sorted(own))
