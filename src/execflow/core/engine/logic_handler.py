"""Checks an exec before it runs."""

from ..exec import Exec


class LogicHandler:
    """Checks an exec before it runs; a draft that accepts everything."""

    def verify_exec_logic(self, _type:type[Exec], start_exec:Exec) -> bool:
        """Returns True for every exec.

        TODO: raise if the logic of `start_exec` doesn't match

        Args:
            _type: The entry of `BaseEngine.EXEC_TYPES` that `start_exec` matched.
        """
        return True
