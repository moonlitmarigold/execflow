from pathlib import Path

import pytest
from execflow import DependencyScope, FunctionExec, PrintResult, SysExec, TerminalDependency, Vars, WriteFile
from pydantic import TypeAdapter

CALLS:list[tuple[DependencyScope, Vars]] = []


class Owner:

    @classmethod
    def record(cls, scope:DependencyScope, vars:Vars):
        CALLS.append((scope, vars))

    def plain(self, scope:DependencyScope, vars:Vars): ...


def test_function_exec_runs_with_the_scope_and_vars():
    vars = Vars()
    with DependencyScope() as scope:
        FunctionExec(Owner, "record").run(scope, vars)
    assert CALLS == [(scope, vars)]


def test_function_exec_round_trips_through_json():
    exec_ = FunctionExec(TerminalDependency, "load")
    adapter = TypeAdapter(FunctionExec)
    raw = adapter.dump_json(exec_)

    assert adapter.validate_json(raw) == exec_
    assert exec_.dump() == {
        "exec": "execflow.execs.function.FunctionExec", "exec_name": "TerminalDependency.load",
        "owner": "execflow.terminal.TerminalDependency", "method": "load",
    }


def test_function_exec_rejects_instance_methods():
    with pytest.raises(TypeError, match="Owner.plain must be a staticmethod or classmethod"):
        FunctionExec(Owner, "plain")


def test_function_exec_rejects_nested_classes():
    class Nested:
        @staticmethod
        def run(scope:DependencyScope, vars:Vars): ...

    with pytest.raises(TypeError, match="must be a module-level class"):
        FunctionExec(Nested, "run")


def test_write_file(tmp_path:Path):
    path = tmp_path / "build" / "Dockerfile"
    with DependencyScope() as scope:
        WriteFile(path, "FROM python\n", mode=0o600).run(scope, Vars())
    assert path.read_text() == "FROM python\n"
    assert path.stat().st_mode & 0o777 == 0o600


def test_print_result_prints_the_content_as_is(capsys):
    content = 'CMD ["gunicorn", "[/app]"]\n'
    with DependencyScope() as scope:
        scope.load_all(PrintResult.NEEDS)
        PrintResult(content).run(scope, Vars())
    assert capsys.readouterr().out == content


def test_sys_exec_is_not_wired_yet():
    with DependencyScope() as scope, pytest.raises(NotImplementedError, match="isn't wired yet"):
        SysExec(("docker", "build", ".")).run(scope, Vars())


def test_exec_name_defaults_to_the_class_name():
    assert PrintResult("hi").exec_name == "PrintResult"


def test_function_exec_name_is_owner_and_method():
    assert FunctionExec(Owner, "record").exec_name == "Owner.record"


def test_dump_includes_the_exec_name():
    assert PrintResult("hi").dump() == {
        "exec": "execflow.execs.extra.PrintResult", "exec_name": "PrintResult", "content": "hi",
    }
