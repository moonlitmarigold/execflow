from execflow import DependencyScope, TerminalDependency
from rich.table import Table


def test_print_now_and_results_on_exit(capsys):
    with DependencyScope() as scope:
        terminal = scope.load(TerminalDependency)
        terminal.print("listing servers")
        terminal.result("server-1", "server-2")

        during = capsys.readouterr()
        assert "listing servers" in during.err
        assert during.out == ""

    assert capsys.readouterr().out == "server-1\nserver-2\n"


def test_long_results_are_not_wrapped(capsys):
    line = "x" * 200
    with DependencyScope() as scope:
        scope.load(TerminalDependency).result(line)

    assert capsys.readouterr().out == f"{line}\n"


def test_rich_renderables(capsys):
    table = Table("server", "ip")
    table.add_row("server-1", "10.0.0.1")
    with DependencyScope() as scope:
        scope.load(TerminalDependency).result(table)

    out = capsys.readouterr().out
    assert "server-1" in out
    assert "10.0.0.1" in out
