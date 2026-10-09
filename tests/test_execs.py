from pathlib import Path

import pytest
from execflow import DependencyScope, FunctionExec, PrintResult, SysExec, TerminalDependency, WriteFile
from pydantic import TypeAdapter

CALLS:list[DependencyScope] = []


class Owner:

    @classmethod
    def record(cls, scope:DependencyScope):
        CALLS.append(scope)

    def plain(self, scope:DependencyScope): ...


def test_function_exec_runs_with_the_scope():
    with DependencyScope() as scope:
        FunctionExec(Owner, "record").run(scope)
    assert CALLS == [scope]


def test_function_exec_round_trips_through_json():
    exec_ = FunctionExec(TerminalDependency, "load")
    adapter = TypeAdapter(FunctionExec)
    raw = adapter.dump_json(exec_)

    assert adapter.validate_json(raw) == exec_
    assert exec_.dump() == {
        "exec": "execflow.execs.FunctionExec", "owner": "execflow.terminal.TerminalDependency", "method": "load",
    }


def test_function_exec_rejects_instance_methods():
    with pytest.raises(TypeError, match="Owner.plain must be a staticmethod or classmethod"):
        FunctionExec(Owner, "plain")


def test_function_exec_rejects_nested_classes():
    class Nested:
        @staticmethod
        def run(scope:DependencyScope): ...

    with pytest.raises(TypeError, match="must be a module-level class"):
        FunctionExec(Nested, "run")


def test_write_file(tmp_path:Path):
    path = tmp_path / "build" / "Dockerfile"
    with DependencyScope() as scope:
        WriteFile(path, "FROM python\n", mode=0o600).run(scope)
    assert path.read_text() == "FROM python\n"
    assert path.stat().st_mode & 0o777 == 0o600


def test_print_result_prints_the_content_as_is(capsys):
    content = 'CMD ["gunicorn", "[/app]"]\n'
    with DependencyScope() as scope:
        scope.load_all(PrintResult.NEEDS)
        PrintResult(content).run(scope)
    assert capsys.readouterr().out == content


def test_sys_exec_is_not_wired_yet():
    with DependencyScope() as scope, pytest.raises(NotImplementedError, match="isn't wired yet"):
        SysExec(("docker", "build", ".")).run(scope)
