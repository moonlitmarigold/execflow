import pytest
from execflow import DependencyScope, SelectExec, Vars
from termlog import Menu


class Servers:

    @staticmethod
    def names(scope:DependencyScope, vars:Vars) -> list[str]:
        return [f"{vars['prefix']}-1", f"{vars['prefix']}-2"]


@pytest.fixture
def pick_last(monkeypatch):
    monkeypatch.setattr(Menu, "ask", lambda menu: menu.options[-1])


def test_pick_is_stored_in_vars_for_later_execs(pick_last):
    vars = Vars()
    vars["prefix"] = "vps"
    with DependencyScope() as scope:
        SelectExec(Servers, "names", key="server", question="Server?").run(scope, vars)
    assert vars["server"] == "vps-2"


def test_select_exec_dumps_its_key_and_question():
    exec_ = SelectExec(Servers, "names", key="server", question="Server?")
    assert exec_.dump() == {
        "exec": "execflow.execs.select.SelectExec",
        "exec_name": "Servers.names",
        "owner": f"{Servers.__module__}.Servers",
        "method": "names",
        "key": "server",
        "question": "Server?",
    }
