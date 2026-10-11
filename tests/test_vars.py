import pytest
from execflow import Vars


def test_missing_var_raises_with_the_set_keys():
    vars = Vars()
    vars["server"] = "vps-1"
    with pytest.raises(LookupError, match=r"no var 'image' is set yet, set: \['server'\]"):
        _ = vars["image"]


def test_child_reads_through_and_keeps_its_writes():
    run = Vars()
    run["server"] = "vps-1"
    workflow = run.child()
    workflow["image"] = "app:1"

    assert workflow["server"] == "vps-1"
    assert "image" not in run


def test_publish_makes_child_writes_visible_to_later_children():
    run = Vars()
    first = run.child()
    first["image"] = "app:1"
    run.publish(first)

    assert run.child()["image"] == "app:1"
