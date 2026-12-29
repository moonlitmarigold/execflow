"""Errors raised by the engine."""

class UnknownExecType(Exception):
    """Raised when an exec matches none of the types an engine knows."""

    def __init__(self, unknown_exec, _types):
        # TODO: Custom Error Message
        ...

class OrderingCantResolve(Exception):

    def __init__(self, exec1:str, exec2:str, name:str, value:str):
        ...