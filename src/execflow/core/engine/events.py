"""The event blocks that the engine writes to the wide events of execs and flows."""

from wide_events import LogEvent

from .info import ExecInfo


class ExecEvent(LogEvent):
    """What the event of an exec, check or flow says about it, under `exec`::

        {exec: {name: "build", type: "Exec", depth: 1, provided: ["image"]}}

    Names only, never values: an input, an output or a field may be a secret.
    """

    namespace = "exec"
    use_namespace_on_write = True

    @classmethod
    def record(cls, exec_info:ExecInfo) -> None:
        """Writes the `name`, `type` and `depth` of the exec to the current event."""
        cls.set(name=exec_info._exec.exec_name, type=exec_info.exec_type.__name__, depth=exec_info.depth)


class FlowEvent(LogEvent):
    """What the event of a flow says about its steps, under `flow`::

        {flow: {steps: ["build", "push"], skipped: ["push"], missing_inputs: {"notify": ["channel"]}}}

    `skipped` are the steps of the body that never ran, `missing_inputs` the inputs that kept a teardown step from
    running.
    """

    namespace = "flow"
    use_namespace_on_write = True
