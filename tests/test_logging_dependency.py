import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

from cli_parser import Flag
from pytest import fixture, raises
from wide_events import LoggerNames, Settings, log_event

from execflow import (
    App, AppSettings, CoreSettings, DependencyScope, DirectoryDependency, ExecflowBaseArg, ExecflowParseModel,
    LoggingDependency, SettingsDependency,
)


@dataclass(frozen=True)
class DebugFlag(Flag, ExecflowBaseArg):
    short: str = "d"
    long: str = "debug"
    optional: bool = True
    default = False

    def on_settings(self, core_settings, app_settings, scope):
        app_settings.debug = True


class Args(ExecflowParseModel):
    debug: Annotated[bool, DebugFlag()]


@fixture
def root(tmp_path):
    return tmp_path / "app"


@fixture
def startup_log(tmp_path):
    return tmp_path / "log_app-startup.jsonl"


@fixture
def scope(root):
    with DependencyScope() as scope:
        scope.provide(core=CoreSettings(name="log_app", root_path=root), app=AppSettings())
        yield scope


@log_event
def early(): ...


@log_event
def late(): ...


def debug_is_on() -> bool:
    return logging.getLogger(LoggerNames.DEBUG).isEnabledFor(logging.DEBUG)


def messages(log_file) -> list[str]:
    """The logged messages without the events of the dependencies."""
    return [record["message"] for record in map(json.loads, log_file.read_text().splitlines())
            if "dependency" not in record.get("event", {})]


def test_logs_to_the_startup_file_without_a_directory(scope, startup_log, root):
    # load_all brings the settings along through DEPENDS_ON
    scope.load_all([LoggingDependency])
    early()

    assert messages(startup_log) == ["early"]
    assert not root.exists()
    assert not debug_is_on()


def test_the_directory_moves_the_log_into_itself(scope, startup_log, root):
    scope.load_all([LoggingDependency])
    early()
    scope.load_all([DirectoryDependency])
    late()

    assert "early" in messages(startup_log)
    assert "late" not in messages(startup_log)
    assert messages(root / "recent_log.jsonl") == ["late"]


def test_a_failing_directory_is_in_the_startup_file(scope, startup_log, root):
    root.write_text("a file where the folder should be")
    with raises(OSError):
        scope.load_all([DirectoryDependency])

    events = [json.loads(line)["event"] for line in startup_log.read_text().splitlines()]
    assert events[-1]["outcome"] == "failed"
    assert "exception" in events[-1]


def test_the_log_in_the_directory_holds_one_run_and_can_be_loaded(root):
    for _ in range(2):
        with DependencyScope() as scope:
            scope.provide(core=CoreSettings(root_path=root), app=AppSettings())
            scope.load_all([DirectoryDependency])
            early()
            # the apply() after parsing keeps what was logged before it
            scope.get(LoggingDependency).apply()
            late()
            log = scope.get(DirectoryDependency).directory.most_recent_log

    assert messages(log.path) == ["early", "late"]
    # the second run emptied the file, and the log can be loaded back
    assert len([event for event in log.load_file() if event["message"] == "early"]) == 1


def test_apply_picks_up_changed_settings(scope):
    scope.load_all([LoggingDependency])
    app = scope.get(SettingsDependency).app
    app.debug = True
    assert not debug_is_on()

    scope.get(LoggingDependency).apply()
    assert debug_is_on()
    # the settings keep their own config
    assert app.logging_settings == Settings()


def test_logging_settings_can_switch_debug_on_alone():
    with DependencyScope() as scope:
        scope.provide(core=CoreSettings(), app=AppSettings(logging_settings=Settings(debug=True)))
        scope.load_all([LoggingDependency])
        assert debug_is_on()


def test_a_config_without_a_file_handler_is_kept():
    config = {"version": 1, "disable_existing_loggers": False}
    for logging_settings in (Settings(logging=None), Settings(logging=config)):
        with DependencyScope() as scope:
            scope.provide(core=CoreSettings(), app=AppSettings(logging_settings=logging_settings))
            scope.load_all([LoggingDependency])
            assert scope.get(LoggingDependency).logging_config() == logging_settings.logging


def test_needs_the_settings_first():
    with DependencyScope() as scope, raises(LookupError, match="SettingsDependency"):
        scope.load(LoggingDependency)


def test_the_app_logs_while_parsing_and_applies_the_parsed_args(root, parse_args):
    class LoggedCore(CoreSettings):
        root_path: Path = root

    class LoggedApp(App):
        base_parser_model = Args
        core_settings = LoggedCore

    app = LoggedApp()
    with app.scope:
        assert not debug_is_on()

        parse_args(app, "--debug")
        assert debug_is_on()

    # the engine logs the flow, with the parsing nested in the event of its step
    events = [json.loads(line)["event"] for line in (root / "recent_log.jsonl").read_text().splitlines()
              if "event" in json.loads(line)]
    [flow] = [event for event in events if event.get("exec", {}).get("name") == "parse"]
    step = flow["nested_events"][-1]
    assert step["exec"]["name"] == "App.parse_arguments"
    assert "parse_from_command" in str(step["nested_events"])
