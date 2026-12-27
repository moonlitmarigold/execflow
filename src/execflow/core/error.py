"""Errors raised by the engine."""

class UnknownExecType(Exception):
    """Raised when an exec matches none of the types an engine knows."""

    def __init__(self, unknown_exec, _types):
        ...