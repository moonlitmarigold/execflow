from pytest import raises

from execflow import AppSettings, CoreSettings, DependencyScope, SettingsDependency
from execflow.inject import ArgumentNotLoaded


class Core(CoreSettings):
    name: str = "settings_app"


class RunSettings(AppSettings):
    region: str = "eu"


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
