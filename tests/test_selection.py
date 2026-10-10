import pytest
from execflow import DependencyScope, SelectExec, Selections
from termlog import Menu


class Servers:

    @staticmethod
    def names(scope:DependencyScope) -> list[str]:
        return ["vps-1", "vps-2"]


@pytest.fixture
def pick_last(monkeypatch):
    monkeypatch.setattr(Menu, "ask", lambda menu: menu.options[-1])


def test_pick_is_stored_for_later_execs(pick_last):
    with DependencyScope() as scope:
        scope.load_all(SelectExec.NEEDS)
        SelectExec(Servers, "names", key="server", question="Server?").run(scope)
        assert scope.Selections["server"] == "vps-2"


def test_missing_pick_raises():
    with DependencyScope() as scope:
        selections = scope.load(Selections)
        with pytest.raises(LookupError, match="nothing was picked for 'server'"):
            _ = selections["server"]


def test_select_exec_dumps_its_key_and_question():
    exec_ = SelectExec(Servers, "names", key="server", question="Server?")
    assert exec_.dump() == {
        "exec": "execflow.selection.SelectExec",
        "owner": f"{Servers.__module__}.Servers",
        "method": "names",
        "key": "server",
        "question": "Server?",
    }
