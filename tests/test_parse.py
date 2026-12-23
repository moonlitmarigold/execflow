from execflow import App, DependencyScope
from execflow import AppSettings, CoreSettings
from execflow import ExecflowParseModel, ExecflowBaseArg
from cli_parser import Flag
from dataclasses import dataclass
from typing import Annotated, Self
from wide_events import Settings
from execflow import Dependency

class TestDep(Dependency):

    @classmethod
    def load(cls, scope: "DependencyScope") -> Self:
        pass

class Core(CoreSettings):

    name: str = "test_app"
    version: str = "1.0"

class TestAppSettings(AppSettings):

    debug: bool = False
    logging_settings: Settings = Settings(logging=None)  # tests never write a log file

@dataclass(frozen=True)
class DebugFlag(Flag, ExecflowBaseArg):

    short: str = "d"
    long: str = "debug"
    optional: bool = True
    default = False

    def on_settings(self, core_settings:CoreSettings, app_settings:AppSettings, scope:DependencyScope):
        app_settings.debug = True
        scope.load(TestDep)

class BasePars(ExecflowParseModel):

    debug:Annotated[bool, DebugFlag()]

class TestApp(App):

    base_parser_model = BasePars

    core_settings = Core
    app_settings = TestAppSettings


def test_debug_parsing():
    d = BasePars.parse_from_command([], 0)[0] #TODO: Test just "" on cli parser
    assert d.debug is False

    app = TestAppSettings()
    d.set_settings(Core(), app, DependencyScope())

    assert app.debug is True

def test_app_parsing():
    _, core, app = TestApp().parse_arguments(DependencyScope(), ["--debug"])
    assert app.debug is True

    assert Settings.active().debug is True


