"""Errors raised by the engine."""

class UnknownExecType(Exception):
    """Raised when an exec matches none of the types an engine knows."""

    def __init__(self, unknown_exec, _types):
        # TODO: Custom Error Message
        ...

class CheckFailed(Exception):
    """Raised by the `run()` of a check to fail with a reason, e.g. `raise CheckFailed("disk is 95% full")`."""

class OrderingCantResolve(Exception):

    def __init__(self, exec1:str, exec2:str, name:str, value:str):
        ...