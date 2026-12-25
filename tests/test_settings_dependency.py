from dataclasses import dataclass
from typing import Annotated

from cli_parser import Flag
from pytest import fixture, raises

from execflow import (
    App, AppSettings, CoreSettings, Dependency, DependencyScope, ExecflowBaseArg, ExecflowParseModel,
    SettingsDependency,
)
from execflow.core.inject import ArgumentNotLoaded


class Core(CoreSettings):
    name: str = "settings_app"


class RunSettings(AppSettings):
    region: str = "eu"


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


class NeedsSettings(Dependency):
    DEPENDS_ON = (SettingsDependency,)

    def __init__(self, settings):
        self.settings = settings

    @classmethod
    def load(cls, scope):
        return cls(scope.get(SettingsDependency))

    def exit(self): ...


class SettingsApp(App):
    base_parser_model = Args
    core_settings = Core
    app_settings = RunSettings

    BASE_DEPENDENCIES = (NeedsSettings,)


@fixture
def app():
    app = SettingsApp()
    yield app
    app.scope.close()


def test_combines_the_provided_core_and_app_settings():
    core, run = Core(), RunSettings()
    with DependencyScope() as scope:
        scope.provide(core=core, app=run)
        settings = scope.load(SettingsDependency)
        assert settings.core is core
        assert settings.app is run


def test_missing_settings_raise_with_their_name():
    with DependencyScope() as scope:
        scope.provide(core=Core())
        with raises(ArgumentNotLoaded, match="'app'"):
            scope.load(SettingsDependency)


def test_the_app_loads_its_own_settings_classes(app):
    settings = app.scope.get(SettingsDependency)
    assert settings.core.name == "settings_app"
    assert settings.app.region == "eu"


def test_parsed_args_reach_what_already_holds_the_settings(app):
    held = app.scope.get(NeedsSettings).settings
    assert held.app.debug is False

    app.parse_arguments(app.scope, ["--debug"])
    assert held.app.debug is True


def test_each_app_gets_fresh_settings():
    first = SettingsApp()
    first.scope.get(SettingsDependency).app.debug = True
    first.scope.close()

    second = SettingsApp()
    assert second.scope.get(SettingsDependency).app.debug is False
    second.scope.close()
